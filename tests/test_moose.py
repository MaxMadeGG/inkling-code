"""These run without Ollama or the internet. /improve throws a change away if they fail."""
import ast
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


class ChatUI(FakeUI):
    def __init__(self, lines):
        super().__init__()
        self.lines = list(lines)
        self.text = ""
        self.finished = 0

    def banner(self, facts):
        pass

    def read_line(self):
        return self.lines.pop(0)

    def begin(self):
        pass

    def on_text(self, chunk):
        self.text += chunk

    def on_tool(self, name, detail):
        pass

    def finish(self, learned):
        self.finished += 1

    def stopped(self):
        pass


class Chatting(unittest.TestCase):
    """A code change that stops Moose chatting is thrown away, even if everything else still runs."""

    def setUp(self):
        for name, stand_in in (
            ("plan_search", lambda history, text, rows: ""),
            ("ollama_chat", lambda messages, on_text=None: on_text("A real reply.") or "A real reply."),
        ):
            self.addCleanup(setattr, moose, name, getattr(moose, name))
            setattr(moose, name, stand_in)
        self.memory = moose.Memory(Path(tempfile.mkdtemp()) / "memory.db")

    def test_a_message_gets_a_reply(self):
        ui = ChatUI(["hello", "/quit"])
        moose.repl(self.memory, ui)
        self.assertEqual(ui.text, "A real reply.")
        self.assertEqual(ui.finished, 1)

    def test_conversation_is_remembered_between_messages(self):
        seen = []
        original = moose.ollama_chat

        def recording(messages, on_text=None):
            seen.append(messages)
            return original(messages, on_text)

        moose.ollama_chat = recording
        moose.repl(self.memory, ChatUI(["first message", "second message", "/quit"]))
        self.assertIn("first message", json.dumps(seen[1]))

    def test_saying_remember_saves_a_note(self):
        ui = ChatUI(["remember that R3 is 10k", "/quit"])
        moose.repl(self.memory, ui)
        self.assertEqual(self.memory.recent()[0][2], "R3 is 10k")

    def test_commands_and_chat_mix(self):
        ui = ChatUI(["/notes", "hello", "/quit"])
        moose.repl(self.memory, ui)
        self.assertEqual(ui.text, "A real reply.")
        self.assertTrue(ui.messages)

    def test_real_terminal_view_shows_a_reply(self):
        ui = moose_ui.ChatUI()
        ui.output = Capture()
        ui.spinner.start = lambda label: None
        ui.begin()
        ui.on_text("A real reply.")
        ui.finish(0)
        self.assertIn("A real reply.", ui.output.text)


class Commands(unittest.TestCase):
    """A code change that breaks these commands is thrown away."""

    def setUp(self):
        self.calls = []
        for name in ("improve", "improve_code", "undo"):
            self.record(name)

    def record(self, name):
        original = getattr(moose_improve, name)
        setattr(moose_improve, name, lambda *args, **kwargs: self.calls.append(name))
        self.addCleanup(setattr, moose_improve, name, original)

    def run_command(self, line):
        ui = FakeUI()
        memory = moose.Memory(Path(tempfile.mkdtemp()) / "memory.db")
        result = moose.handle_command(line, memory, [], ui)
        return result, " ".join(ui.messages)

    def test_quit_ends_the_chat(self):
        self.assertFalse(self.run_command("/quit")[0])
        self.assertTrue(self.run_command("/notes")[0])

    def test_improve_commands_still_reach_improve(self):
        self.run_command("/improve be funnier")
        self.run_command("/improve code add a thing")
        self.run_command("/undo")
        self.assertEqual(self.calls, ["improve", "improve_code", "undo"])

    def test_every_command_runs(self):
        """Commands added by /improve code get run here, with memory in a temporary folder."""
        tree = ast.parse((ROOT / "moose.py").read_text(encoding="utf-8"))
        function = moose_improve.functions_in(tree)["handle_command"]
        commands = {
            node.comparators[0].value
            for node in ast.walk(function)
            if isinstance(node, ast.Compare) and isinstance(node.comparators[0], ast.Constant)
            and isinstance(node.comparators[0].value, str) and node.comparators[0].value.startswith("/")
        }
        for command in commands - {"/quit", "/exit"}:
            for line in (command, f"{command} 1", f"{command} word"):
                self.run_command(line)

    def test_help_lists_commands(self):
        text = self.run_command("/help")[1]
        for command in ("/notes", "/forget", "/clear", "/improve", "/undo", "/key", "/quit"):
            self.assertIn(command, text)

    def test_key_is_saved_and_never_shown(self):
        result, text = self.run_command("/key tvly-secret")
        self.addCleanup(moose.TAVILY_KEY_FILE.unlink, missing_ok=True)
        self.assertEqual(moose.tavily_key(), "tvly-secret")
        self.assertNotIn("tvly-secret", text)


SOURCE = """import re

LIMIT = 3


def editable(text):
    return text


class Thing:
    def show(self):
        return 1
"""


class CodeChanges(unittest.TestCase):
    def apply(self, name, code, source=SOURCE, file="moose_ui.py"):
        return moose_improve.apply_change(source, file, name, code)

    def rejects(self, name, code, source=SOURCE, file="moose_ui.py"):
        with self.assertRaises(ValueError):
            self.apply(name, code, source, file)

    def test_replaces_a_function(self):
        updated = self.apply("editable", "def editable(text):\n    return text.upper()\n")
        self.assertIn("text.upper()", updated)
        self.assertNotIn("return text\n", updated)

    def test_replaces_a_method_keeping_its_indent(self):
        updated = self.apply("Thing.show", "def show(self):\n    return 2\n")
        self.assertIn("    def show(self):\n        return 2", updated)

    def test_adds_a_new_function(self):
        updated = self.apply("fresh", "def fresh():\n    return 2\n")
        self.assertIn("def fresh", updated)
        self.assertIn("def editable", updated)

    def test_new_function_goes_before_code_that_may_use_it(self):
        updated = self.apply("fresh", "def fresh():\n    return 2\n")
        self.assertLess(updated.index("def fresh"), updated.index("def editable"))

    def test_protected_functions_are_refused(self):
        for name in (
            "ask", "unsupported_numbers", "check_public_url", "tavily_key", "system_message", "learn",
            "protected_command", "search_tavily", "main",
        ):
            source = (ROOT / "moose.py").read_text(encoding="utf-8")
            short = name
            self.rejects(name, f"def {short}(*args):\n    return 1\n", source, "moose.py")

    def test_cannot_shadow_imports_or_constants(self):
        self.rejects("re", "def re():\n    return 1\n")
        self.rejects("LIMIT", "def LIMIT():\n    return 1\n")
        self.rejects("Thing", "def Thing():\n    return 1\n")

    def test_refuses_risky_code(self):
        for body in (
            "import os", "from pathlib import Path", "eval('1')", "exec('1')", "open('x')", "os.remove('x')",
            "subprocess.run('x')", "getattr(text, 'x')", "text.__class__", "global LIMIT", "sys.modules",
            "moose_improve.undo", "tavily_key()", "http_get('http://x')", "text.value = 1",
        ):
            self.rejects("editable", f"def editable(text):\n    {body}\n")

    def test_commands_cannot_read_the_search_key(self):
        source = (ROOT / "moose.py").read_text(encoding="utf-8")
        function = moose_improve.functions_in(ast.parse(source))["handle_command"]
        text = ast.get_source_segment(source, function)
        for leak in ("TAVILY_KEY_FILE.read_text()", "tavily_key()", "os.environ"):
            with self.assertRaises(ValueError):
                self.apply(
                    "handle_command",
                    text.replace("    return True\n", f"    ui.info({leak})\n    return True\n"),
                    source, "moose.py",
                )

    def test_keeps_risky_parts_a_function_already_had(self):
        source = SOURCE + "\n\ndef old():\n    return open('x')\n"
        self.assertIn("return 2", self.apply("old", "def old():\n    open('x')\n    return 2\n", source))

    def test_refuses_broken_or_mismatched_code(self):
        self.rejects("editable", "def editable(:\n")
        self.rejects("editable", "def other():\n    return 1\n")
        self.rejects("editable", "x = 1\n")
        self.rejects("editable", "def editable(text):\n    return 1\n\n\ndef extra():\n    return 2\n")
        self.rejects("editable", "def editable(text):\n    return '\x1b[2J'\n".replace("\\x1b", "\x1b"))


class ImproveCodeFlow(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "moose_ui.py").write_text("def show():\n    return 1\n", encoding="utf-8")
        (self.root / "moose.py").write_text("def ask():\n    return 1\n", encoding="utf-8")
        run_git(self.root, "init", "-b", "main")
        run_git(self.root, "config", "user.name", "Test")
        run_git(self.root, "config", "user.email", "test@example.com")
        run_git(self.root, "add", "-A")
        run_git(self.root, "commit", "-m", "start")
        self.test_runs = 0

    def stub_run(self, passed):
        def run(copy):
            self.test_runs += 1
            return passed, "FAIL: test_x"
        return run

    def improve(self, ui, passed=True, reply="```python\ndef show():\n    return 2\n```"):
        return moose_improve.improve_code("show 2", ui, lambda messages: reply, self.root, self.stub_run(passed))

    def code(self):
        return (self.root / "moose_ui.py").read_text(encoding="utf-8")

    def test_applied_after_y_and_tests(self):
        ui = FakeUI("y")
        self.assertTrue(self.improve(ui))
        self.assertIn("return 2", self.code())
        self.assertEqual(self.test_runs, 1)
        self.assertIn("Moose improve: code:", run_git(self.root, "log", "-1", "--format=%s"))
        self.assertEqual(run_git(self.root, "status", "--porcelain"), "")

    def test_nothing_runs_until_approved(self):
        for answer in ("n", "", "yes"):
            self.assertFalse(self.improve(FakeUI(answer)))
        self.assertEqual(self.test_runs, 0)
        self.assertIn("return 1", self.code())

    def test_diff_is_shown_before_asking(self):
        ui = FakeUI("n")
        self.improve(ui)
        self.assertTrue(ui.diffs)

    def test_failed_tests_throw_it_away(self):
        self.assertFalse(self.improve(FakeUI("y"), passed=False))
        self.assertIn("return 1", self.code())

    def test_protected_functions_are_refused(self):
        ui = FakeUI("y")
        self.assertFalse(self.improve(ui, reply="```python\ndef ask():\n    return 2\n```"))
        self.assertEqual(ui.asked, 0)

    def test_placeholder_functions_are_not_applied(self):
        (self.root / "moose_ui.py").write_text("def show():\n    return 1\n\n\ndef keep():\n    return 5\n", encoding="utf-8")
        run_git(self.root, "add", "-A")
        run_git(self.root, "commit", "-m", "more")
        reply = "```python\ndef show():\n    return 2\n\n\ndef keep():\n    # no changes needed\n    pass\n```"
        self.assertTrue(self.improve(FakeUI("y"), reply=reply))
        self.assertIn("return 5", self.code())

    def test_only_functions_are_accepted(self):
        for code in ("import os\ndef show():\n    return 2", "LIMIT = 9", "class X:\n    pass"):
            ui = FakeUI("y")
            self.assertFalse(self.improve(ui, reply=f"```python\n{code}\n```"))
            self.assertEqual(ui.asked, 0)

    def test_stray_lines_beside_a_function_are_not_applied(self):
        reply = "```python\ndef show():\n    return 2\n\n\nshow()\nLIMIT = 9\n```"
        self.assertTrue(self.improve(FakeUI("y"), reply=reply))
        self.assertNotIn("LIMIT", self.code())

    def test_broken_code_gets_one_retry(self):
        replies = ["```python\ndef show(:\n```", "```python\ndef show():\n    return 2\n```"]
        result = moose_improve.improve_code(
            "show 2", FakeUI("y"), lambda messages: replies.pop(0), self.root, self.stub_run(True)
        )
        self.assertTrue(result)
        self.assertEqual(replies, [])

    def test_repeated_imports_are_ignored_but_new_ones_are_not(self):
        (self.root / "moose.py").write_text("from datetime import date\n\n\ndef ask():\n    return 1\n", encoding="utf-8")
        repeated = "```python\nfrom datetime import date\n\n\ndef show():\n    return date.today()\n```"
        self.assertEqual(moose_improve.functions_in_reply(repeated, self.root)[0][1], "show")
        with self.assertRaises(ValueError):
            moose_improve.functions_in_reply("```python\nimport os\n\n\ndef show():\n    return 2\n```", self.root)

    def test_new_helpers_go_in_moose_py(self):
        reply = "```python\ndef helper():\n    return 3\n\n\ndef show():\n    return helper()\n```"
        changes = moose_improve.functions_in_reply(reply, self.root)
        self.assertEqual([c[:2] for c in changes], [("moose.py", "helper"), ("moose_ui.py", "show")])

    def test_a_reply_with_no_code_changes_nothing(self):
        ui = FakeUI("y")
        self.assertFalse(self.improve(ui, reply="Sorry, I can't do that."))
        self.assertEqual(ui.asked, 0)

    def test_undo_takes_it_back(self):
        self.improve(FakeUI("y"))
        self.assertTrue(moose_improve.undo(FakeUI(), self.root))
        self.assertIn("return 1", self.code())

    def test_prompt_contains_no_web_or_memory_text(self):
        seen = []
        moose_improve.propose_code("show 2", self.root, lambda messages: seen.append(messages[0]["content"]) or "")
        self.assertNotIn("Web results", seen[0])
        self.assertNotIn("From your memory", seen[0])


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
