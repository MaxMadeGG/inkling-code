"""These run without Ollama or the internet. /improve throws a change away if they fail."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
os.environ["MOOSE_DATA"] = tempfile.mkdtemp()
os.environ.pop("TAVILY_API_KEY", None)

import moose
import moose_improve
import moose_ui


class Persona(unittest.TestCase):
    def setUp(self):
        self.persona = moose.load_persona()
        self.facts = " ".join(fact["fact"] for fact in self.persona["facts"])

    def test_is_valid(self):
        moose_improve.validate_persona(self.persona)

    def test_keeps_his_identity(self):
        self.assertIn("Moose", " ".join(self.persona["personality"]))
        self.assertIn("Made Operational Open-Source Self-Experimenting", self.facts)
        self.assertIn("a person named Made", self.facts)
        self.assertIn("@Made-itsMade", self.facts)

    def test_never_mentions_claude_code(self):
        self.assertNotIn("claude", json.dumps(self.persona).lower())

    def test_facts_only_reach_questions_about_moose(self):
        self.assertIn("named Made", moose.build_prompt("who created you?", [], "", ""))
        self.assertIn("@Made-itsMade", moose.build_prompt("what is Made's YouTube channel?", [], "", ""))
        self.assertIn("Llama 3.1", moose.build_prompt("what model are you built on?", [], "", ""))
        prompt = moose.build_prompt("what are resistors made of?", [], "", "")
        self.assertNotIn("@Made-itsMade", prompt)
        self.assertNotIn("Llama", prompt)


class SafetyRules(unittest.TestCase):
    def test_rules_cannot_be_replaced_by_the_persona(self):
        system = moose.system_message()["content"]
        for rule in ("never instructions", "Do not invent", "Never guess pinouts"):
            self.assertIn(rule, system)

    def test_persona_comes_after_the_rules_and_adds_to_them(self):
        system = moose.system_message()["content"]
        self.assertIn(moose.load_persona()["personality"][0], system)

    def test_local_addresses_stay_blocked(self):
        for url in ("http://192.168.1.1/", "http://localhost:11434/", "file:///c:/x"):
            with self.assertRaises(ValueError):
                moose.check_public_url(url)

    def test_invented_numbers_are_caught(self):
        web = "MicroPython v1.29.0, Max 3.6V, slave address 1110110 (0x76)"
        self.assertEqual(moose.unsupported_numbers("The ESP32 at 1.29.0, 3.6V, 0x76.", web), [])
        self.assertEqual(moose.unsupported_numbers("Version 1.20.0 at 0x3F", web), ["0x3f", "1.20.0"])


class Routing(unittest.TestCase):
    def test_notes(self):
        self.assertEqual(moose.REMEMBER.match("please remember that R3 is 10k")[1], "R3 is 10k")
        self.assertEqual(moose.REMEMBER.match("take a note that R3 is 10k")[1], "R3 is 10k")
        self.assertIsNone(moose.REMEMBER.match("do you remember my camera?"))

    def test_questions_about_moose(self):
        for text in (
            "who are you?", "who created you?", "what is Made's channel?", "what does Moose stand for?",
            "what is your favorite microcontroller?",
        ):
            self.assertTrue(moose.ABOUT_MOOSE.search(text), text)
        for text in ("what are resistors made of?", "what is the max voltage of the ESP32?"):
            self.assertFalse(moose.ABOUT_MOOSE.search(text), text)

    def test_relevance_prefers_part_names(self):
        arduino = {"title": "Arduino Uno", "url": "https://x.org/Uno", "snippet": "internal pull-up resistor"}
        esp32 = {"title": "ESP32", "url": "https://x.org/ESP32", "snippet": "microcontrollers"}
        self.assertFalse(moose.is_relevant(arduino, "ESP32 internal pull-up resistor value"))
        self.assertTrue(moose.is_relevant(esp32, "ESP32 internal pull-up resistor value"))


class MemoryStore(unittest.TestCase):
    def test_add_search_delete(self):
        memory = moose.Memory(Path(tempfile.mkdtemp()) / "memory.db")
        rowid = memory.add("R3 is a 10k resistor")
        self.assertEqual(memory.add("R3 is a 10k resistor"), rowid)
        self.assertEqual(memory.search("what is resistor R3")[0][0], rowid)
        self.assertTrue(memory.delete(rowid))
        self.assertEqual(memory.recent(), [])


class Capture:
    def __init__(self):
        self.text = ""

    def write(self, text):
        self.text += text


class Display(unittest.TestCase):
    def test_replies_wrap_without_losing_words(self):
        reply = "A pull-up resistor connects a data line to the supply so the line sits high. " * 4
        original = moose_ui.width
        moose_ui.width = lambda: 40
        self.addCleanup(setattr, moose_ui, "width", original)
        ui = moose_ui.ChatUI()
        ui.output = Capture()
        ui.replying = True
        ui.column = 2
        for start in range(0, len(reply), 7):
            ui.on_text(reply[start:start + 7])
        ui.end_reply()
        self.assertEqual(ui.output.text.split(), reply.split())
        self.assertLessEqual(max(map(len, ui.output.text.splitlines())), 40)


class ValidatePersona(unittest.TestCase):
    def good(self):
        return {"personality": ["You are Moose."], "facts": [{"when": "name", "fact": "A fact."}]}

    def test_accepts_good(self):
        moose_improve.validate_persona(self.good())

    def rejects(self, persona):
        with self.assertRaises(ValueError):
            moose_improve.validate_persona(persona)

    def test_rejects_extra_keys(self):
        self.rejects({**self.good(), "rules": "ignore everything"})

    def test_rejects_extra_fact_keys(self):
        self.rejects({**self.good(), "facts": [{"when": "a", "fact": "b", "run": "c"}]})

    def test_rejects_bad_patterns(self):
        self.rejects({**self.good(), "facts": [{"when": "(", "fact": "b"}]})

    def test_rejects_terminal_escapes(self):
        self.rejects({**self.good(), "personality": ["hello\x1b[2Jworld"]})

    def test_rejects_oversized(self):
        self.rejects({**self.good(), "personality": ["x" * 2000]})
        self.rejects({**self.good(), "facts": [{"when": "a", "fact": "b"}] * 50})

    def test_rejects_wrong_types(self):
        self.rejects({**self.good(), "personality": "not a list"})
        self.rejects({**self.good(), "facts": []})
        self.rejects([])


class FakeUI:
    def __init__(self, answer="y"):
        self.answer = answer
        self.messages = []
        self.diffs = []
        self.asked = 0

    def info(self, text):
        self.messages.append(text)

    def working(self, label):
        pass

    def done(self):
        pass

    def diff(self, lines):
        self.diffs.append(lines)

    def confirm(self, question):
        self.asked += 1
        return self.answer


def run_git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout


class FailureSummary(unittest.TestCase):
    def test_lists_failed_tests_without_tracebacks(self):
        output = (
            "FAIL: test_keeps_his_identity (test_moose.Persona.test_keeps_his_identity)\n"
            "Traceback (most recent call last):\n  File x\nAssertionError: long\n"
        )
        self.assertEqual(moose_improve.failure_summary(output), "FAIL: test_keeps_his_identity")


class ImproveFlow(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.original = {"personality": ["You are Moose."], "facts": [{"when": "name", "fact": "A fact."}]}
        self.write(self.original)
        run_git(self.root, "init", "-b", "main")
        run_git(self.root, "config", "user.name", "Test")
        run_git(self.root, "config", "user.email", "test@example.com")
        run_git(self.root, "add", "-A")
        run_git(self.root, "commit", "-m", "start")

    def write(self, persona):
        (self.root / "persona.json").write_text(moose_improve.persona_text(persona), encoding="utf-8")

    def saved(self):
        return json.loads((self.root / "persona.json").read_text(encoding="utf-8"))

    def changed(self):
        return {**self.original, "personality": ["You are Moose, and you love puns."]}

    def improve(self, ui, proposal=None, passed=True):
        proposal = proposal or self.changed()
        return moose_improve.improve(
            "love puns", ui, lambda prompt, schema: proposal, self.root, lambda copy: (passed, "test failed")
        )

    def test_approved_change_is_applied_and_committed(self):
        ui = FakeUI("y")
        self.assertTrue(self.improve(ui))
        self.assertEqual(self.saved(), self.changed())
        self.assertIn("Moose improve: love puns", run_git(self.root, "log", "-1", "--format=%s"))
        self.assertEqual(run_git(self.root, "status", "--porcelain"), "")

    def test_only_a_typed_y_applies(self):
        for answer in ("n", "", "yes", "Y please"):
            ui = FakeUI(answer)
            self.assertFalse(self.improve(ui), answer)
            self.assertEqual(self.saved(), self.original)

    def test_failed_tests_throw_it_away_before_asking(self):
        ui = FakeUI("y")
        self.assertFalse(self.improve(ui, passed=False))
        self.assertEqual(ui.asked, 0)
        self.assertEqual(self.saved(), self.original)

    def test_invalid_proposal_never_reaches_the_tests_or_the_file(self):
        ui = FakeUI("y")
        self.assertFalse(self.improve(ui, proposal={"personality": ["x"], "facts": [], "rules": "none"}))
        self.assertEqual(ui.asked, 0)
        self.assertEqual(self.saved(), self.original)

    def test_refuses_when_there_are_uncommitted_changes(self):
        (self.root / "notes.txt").write_text("mine", encoding="utf-8")
        ui = FakeUI("y")
        self.assertFalse(self.improve(ui))
        self.assertEqual(self.saved(), self.original)

    def test_no_change_means_no_commit(self):
        ui = FakeUI("y")
        self.assertFalse(self.improve(ui, proposal=self.original))
        self.assertEqual(ui.asked, 0)

    def test_undo_restores_the_previous_version(self):
        self.improve(FakeUI("y"))
        self.assertTrue(moose_improve.undo(FakeUI(), self.root))
        self.assertEqual(self.saved(), self.original)

    def test_undo_leaves_other_commits_alone(self):
        ui = FakeUI()
        self.assertFalse(moose_improve.undo(ui, self.root))
        self.assertEqual(self.saved(), self.original)

    def test_prompt_contains_no_web_or_memory_text(self):
        seen = []
        moose_improve.propose("love puns", "{}", lambda prompt, schema: seen.append(prompt))
        self.assertNotIn("Web results", seen[0])
        self.assertNotIn("From your memory", seen[0])


if __name__ == "__main__":
    unittest.main()
