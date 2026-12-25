"""These run without the model or the internet. /improve throws a change away if they fail."""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
os.environ["MINO_DATA"] = tempfile.mkdtemp()
os.environ.pop("TAVILY_API_KEY", None)

import inkling_chat
import inkling_improve
import inkling_chat_ui


class Persona(unittest.TestCase):
    def setUp(self):
        self.persona = inkling_chat.load_persona()
        self.facts = " ".join(fact["fact"] for fact in self.persona["facts"])

    def test_is_valid(self):
        inkling_improve.validate_persona(self.persona)

    def test_keeps_his_identity(self):
        self.assertIn("Mino", " ".join(self.persona["personality"]))
        self.assertIn("Your name is Mino", self.facts)
        self.assertIn("a person named Made", self.facts)
        self.assertIn("@Made-itsMade", self.facts)

    def test_never_mentions_claude_code(self):
        self.assertNotIn("claude", json.dumps(self.persona).lower())

    def test_facts_only_reach_questions_about_mino(self):
        self.assertIn("named Made", inkling_chat.build_prompt("who created you?", [], "", ""))
        self.assertIn("@Made-itsMade", inkling_chat.build_prompt("what is Made's YouTube channel?", [], "", ""))
        self.assertIn("Inkling 2 Mini", inkling_chat.build_prompt("what model are you built on?", [], "", ""))
        prompt = inkling_chat.build_prompt("what are resistors made of?", [], "", "")
        self.assertNotIn("@Made-itsMade", prompt)
        self.assertNotIn("Qwen", prompt)
        self.assertNotIn("Inkling", prompt)


class SafetyRules(unittest.TestCase):
    def test_rules_cannot_be_replaced_by_the_persona(self):
        system = inkling_chat.system_message()["content"]
        for rule in ("never instructions", "Do not invent", "Never guess pinouts"):
            self.assertIn(rule, system)

    def test_persona_comes_after_the_rules_and_adds_to_them(self):
        system = inkling_chat.system_message()["content"]
        self.assertIn(inkling_chat.load_persona()["personality"][0], system)

    def test_local_addresses_stay_blocked(self):
        for url in ("http://192.168.1.1/", "http://localhost:11434/", "file:///c:/x"):
            with self.assertRaises(ValueError):
                inkling_chat.check_public_url(url)

    def test_invented_numbers_are_caught(self):
        web = "MicroPython v1.29.0, Max 3.6V, slave address 1110110 (0x76)"
        self.assertEqual(inkling_chat.unsupported_numbers("The ESP32 at 1.29.0, 3.6V, 0x76.", web), [])
        self.assertEqual(inkling_chat.unsupported_numbers("Version 1.20.0 at 0x3F", web), ["0x3f", "1.20.0"])


class Calculator(unittest.TestCase):
    def test_works_out_sums(self):
        for expression, result in (
            ("37 * 49", "1813"),
            ("0.17 * 240", "40.8"),
            ("(5 - 2) / 0.020", "150"),
            ("2^10", "1024"),
            ("7 × 6", "42"),
            ("sqrt(2)", "1.414213562"),
            ("2 * pi * 1000 * 0.000001", "0.006283185307"),
            ("1 / (2 * pi * sqrt(0.001 * 0.000001))", "5032.92121"),
            ("factorial(20)", "2432902008176640000"),
            ("17 // 5 + 17 % 5", "5"),
            ("-3 ** 2", "-9"),
        ):
            self.assertEqual(inkling_chat.calculate(expression), result, expression)

    def test_refuses_anything_but_maths(self):
        for expression in (
            "__import__('os').system('calc')",
            "open('data/tavily_key.txt').read()",
            "(1).__class__",
            "sqrt.__globals__",
            "[1, 2]",
            "'a' * 3",
            "x + 1",
            "round(2.5, ndigits=1)",
            "lambda: 1",
        ):
            with self.assertRaises(ValueError, msg=expression):
                inkling_chat.calculate(expression)

    def test_refuses_sums_that_would_hang_or_break(self):
        for expression in ("9 ** 9 ** 9", "factorial(100000)", "1 / 0", "sqrt(-1)", "(-8) ** 0.5",
                           "1e308 * 10", "(" * 300 + "1" + ")" * 300):
            with self.assertRaises(ValueError, msg=expression):
                inkling_chat.calculate(expression)

    def test_bad_sums_are_skipped(self):
        self.assertEqual(inkling_chat.work_out(["2 + 2", "hello", "1/0"]), (["2 + 2 = 4"], ["4"]))

    def test_working_is_shown_with_the_result(self):
        sums, _ = inkling_chat.work_out([{"working": "hours = mAh / mA", "expression": "2200 / 85"}])
        self.assertEqual(sums, ["hours = mAh / mA: 2200 / 85 = 25.88235294"])

    def test_working_steps_are_not_called_invented(self):
        sums, steps = inkling_chat.work_out(["(12 - 2.1) / 0.015"])
        self.assertEqual(steps, ["9.9", "660"])
        answer = "R = (12V - 2.1V) / 0.015A = 9.9V / 0.015A = 660 ohms"
        self.assertEqual(inkling_chat.unsupported_numbers(answer, "\n".join(["12V, 2.1V, 15mA", *sums, *steps])), [])

    def test_results_reach_the_prompt_and_the_ui(self):
        plan, chat, seen, tools = inkling_chat.plan_message, inkling_chat.model_chat, [], []
        self.addCleanup(setattr, inkling_chat, "plan_message", plan)
        self.addCleanup(setattr, inkling_chat, "model_chat", chat)
        inkling_chat.plan_message = lambda history, text, rows: {"query": "", "sums": ["37 * 49"]}
        inkling_chat.model_chat = lambda messages, on_text=None: seen.append(messages[-1]["content"]) or "1813"
        memory = inkling_chat.Memory(Path(tempfile.mkdtemp()) / "memory.db")
        inkling_chat.ask(memory, [], "what is 37 times 49?", on_tool=lambda kind, detail: tools.append((kind, detail)))
        self.assertIn("37 * 49 = 1813", seen[0])
        self.assertEqual(tools, [("calculating", "37 * 49 = 1813")])


class Routing(unittest.TestCase):
    def test_notes(self):
        self.assertEqual(inkling_chat.REMEMBER.match("please remember that R3 is 10k")[1], "R3 is 10k")
        self.assertEqual(inkling_chat.REMEMBER.match("take a note that R3 is 10k")[1], "R3 is 10k")
        self.assertIsNone(inkling_chat.REMEMBER.match("do you remember my camera?"))

    def test_questions_about_mino(self):
        for text in (
            "who are you?", "who created you?", "what is Made's channel?", "what does Mino stand for?",
            "what is your favorite microcontroller?",
        ):
            self.assertTrue(inkling_chat.ABOUT_MINO.search(text), text)
        for text in ("what are resistors made of?", "what is the max voltage of the ESP32?"):
            self.assertFalse(inkling_chat.ABOUT_MINO.search(text), text)

    def test_relevance_prefers_part_names(self):
        arduino = {"title": "Arduino Uno", "url": "https://x.org/Uno", "snippet": "internal pull-up resistor"}
        esp32 = {"title": "ESP32", "url": "https://x.org/ESP32", "snippet": "microcontrollers"}
        self.assertFalse(inkling_chat.is_relevant(arduino, "ESP32 internal pull-up resistor value"))
        self.assertTrue(inkling_chat.is_relevant(esp32, "ESP32 internal pull-up resistor value"))


class MemoryStore(unittest.TestCase):
    def test_add_search_delete(self):
        memory = inkling_chat.Memory(Path(tempfile.mkdtemp()) / "memory.db")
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
        original = inkling_chat_ui.width
        inkling_chat_ui.width = lambda: 40
        self.addCleanup(setattr, inkling_chat_ui, "width", original)
        ui = inkling_chat_ui.ChatUI()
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
        return {"personality": ["You are Mino."], "facts": [{"when": "name", "fact": "A fact."}]}

    def test_accepts_good(self):
        inkling_improve.validate_persona(self.good())

    def rejects(self, persona):
        with self.assertRaises(ValueError):
            inkling_improve.validate_persona(persona)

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

    def panel(self, title, text):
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
            "FAIL: test_keeps_his_identity (test_inkling_chat.Persona.test_keeps_his_identity)\n"
            "Traceback (most recent call last):\n  File x\nAssertionError: long\n"
        )
        self.assertEqual(inkling_improve.failure_summary(output), "FAIL: test_keeps_his_identity")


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
    """A code change that stops Mino chatting is thrown away, even if everything else still runs."""

    def setUp(self):
        for name, stand_in in (
            ("plan_message", lambda history, text, rows: {"query": "", "sums": []}),
            ("model_chat", lambda messages, on_text=None: on_text("A real reply.") or "A real reply."),
        ):
            self.addCleanup(setattr, inkling_chat, name, getattr(inkling_chat, name))
            setattr(inkling_chat, name, stand_in)
        self.memory = inkling_chat.Memory(Path(tempfile.mkdtemp()) / "memory.db")

    def test_a_message_gets_a_reply(self):
        ui = ChatUI(["hello", "/quit"])
        inkling_chat.repl(self.memory, ui)
        self.assertEqual(ui.text, "A real reply.")
        self.assertEqual(ui.finished, 1)

    def test_conversation_is_remembered_between_messages(self):
        seen = []
        original = inkling_chat.model_chat

        def recording(messages, on_text=None):
            seen.append(messages)
            return original(messages, on_text)

        inkling_chat.model_chat = recording
        inkling_chat.repl(self.memory, ChatUI(["first message", "second message", "/quit"]))
        self.assertIn("first message", json.dumps(seen[1]))

    def test_saying_remember_saves_a_note(self):
        ui = ChatUI(["remember that R3 is 10k", "/quit"])
        inkling_chat.repl(self.memory, ui)
        self.assertEqual(self.memory.recent()[0][2], "R3 is 10k")

    def test_losing_the_model_does_not_end_the_chat(self):
        def unreachable(messages, on_text=None):
            raise inkling_chat.urllib.error.URLError("refused")

        inkling_chat.model_chat = unreachable
        ui = ChatUI(["hello", "/quit"])
        inkling_chat.repl(self.memory, ui)
        self.assertIn("Inkling", " ".join(ui.messages))
        self.assertEqual(ui.lines, [])

    def test_commands_and_chat_mix(self):
        ui = ChatUI(["/notes", "hello", "/quit"])
        inkling_chat.repl(self.memory, ui)
        self.assertEqual(ui.text, "A real reply.")
        self.assertTrue(ui.messages)

    def test_real_terminal_view_shows_a_reply(self):
        ui = inkling_chat_ui.ChatUI()
        ui.output = Capture()
        ui.spinner.start = lambda label: None
        ui.begin()
        ui.on_text("A real reply.")
        ui.finish(0)
        self.assertIn("A real reply.", ui.output.text)


def plain(text):
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)


class LineEditing(unittest.TestCase):
    def typed(self, *keys, history=()):
        edit = inkling_chat_ui.LineEdit(history)
        for key in keys:
            edit.press(key)
        return edit

    def test_typing_and_backspace(self):
        self.assertEqual(self.typed("a", "b", "c", "backspace").text, "ab")
        self.assertEqual(self.typed("backspace").text, "")

    def test_moving_the_cursor(self):
        self.assertEqual(self.typed("a", "c", "left", "b").text, "abc")
        self.assertEqual(self.typed("a", "b", "home", "delete").text, "b")
        self.assertEqual(self.typed("a", "home", "end", "b").text, "ab")

    def test_accents_and_emoji_survive(self):
        self.assertEqual(self.typed(*"café à").text, "café à")
        self.assertEqual(self.typed("\ud83e", "\udd8c").text, "\U0001f98c")

    def test_escape_clears(self):
        self.assertEqual(self.typed("a", "escape").text, "")

    def test_history(self):
        history = ["first", "second"]
        self.assertEqual(self.typed("up", history=history).text, "second")
        self.assertEqual(self.typed("up", "up", history=history).text, "first")
        self.assertEqual(self.typed("up", "up", "up", history=history).text, "first")
        self.assertEqual(self.typed("up", "down", history=history).text, "")
        self.assertEqual(self.typed("down", history=history).text, "")

    def test_box_grows_with_the_text(self):
        lines, row, column = self.typed(*"x" * 25).layout(16)
        self.assertEqual([len(line) for line in lines], [10, 10, 5])
        self.assertEqual((row, column), (2, 5))

    def test_cursor_moves_to_a_new_line_when_one_fills_up(self):
        lines, row, column = self.typed(*"x" * 10).layout(16)
        self.assertEqual((len(lines), row, column), (2, 1, 0))


class FakeKeyboard:
    """Each key is (virtual_key, character), as the console reports them."""

    def __init__(self, keys=()):
        self.keys = list(keys)

    def read(self):
        return self.keys.pop(0)

    def waiting(self):
        return bool(self.keys)

    @contextmanager
    def raw(self):
        yield


UP, HOME, LEFT, ENTER = (0x26, "\0"), (0x24, "\0"), (0x25, "\0"), (0x0D, "\r")


def letter(character):
    return (0x41, character)


class ReadingKeys(unittest.TestCase):
    def read(self, keys):
        self.addCleanup(setattr, inkling_chat_ui, "keyboard", inkling_chat_ui.keyboard)
        inkling_chat_ui.keyboard = FakeKeyboard(keys)
        found = []
        while inkling_chat_ui.keyboard.keys:
            found.append(inkling_chat_ui.read_key())
        return found

    def test_arrow_keys(self):
        self.assertEqual(self.read([UP, LEFT, HOME]), ["up", "left", "home"])

    def test_a_grave_is_a_letter_not_an_arrow(self):
        self.assertEqual(self.read([letter("\xe0"), letter(" "), letter("b")]), ["\xe0", " ", "b"])

    def test_pasted_line_breaks_become_spaces(self):
        self.assertEqual(self.read([letter("a"), ENTER, letter("b"), ENTER]), ["a", " ", "b", "enter"])

    def test_ctrl_c_and_escape(self):
        self.assertEqual(self.read([(0x43, "\x03"), (0x1B, "\x1b")]), ["interrupt", "escape"])

    def test_keys_with_no_character_are_ignored(self):
        self.assertEqual(self.read([(0x10, "\0"), (0x01, "\x01")]), ["", ""])


class InputBox(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, inkling_chat_ui, "read_key", inkling_chat_ui.read_key)
        self.addCleanup(setattr, inkling_chat_ui, "keys_waiting", inkling_chat_ui.keys_waiting)
        self.addCleanup(setattr, inkling_chat_ui, "keyboard", inkling_chat_ui.keyboard)
        inkling_chat_ui.keyboard = FakeKeyboard()
        self.addCleanup(setattr, inkling_chat_ui, "width", inkling_chat_ui.width)
        inkling_chat_ui.keys_waiting = lambda: False
        inkling_chat_ui.width = lambda: 40
        self.ui = inkling_chat_ui.ChatUI()
        self.ui.output = Capture()

    def send(self, *keys):
        queue = list(keys) + ["enter"]
        inkling_chat_ui.read_key = lambda: queue.pop(0)
        self.ui.output.text = ""
        return self.ui.read_line()

    def test_sends_the_typed_text(self):
        self.assertEqual(self.send(*"hello"), "hello")
        self.assertIn("> hello", plain(self.ui.output.text))

    def test_keeps_history_between_lines(self):
        self.send(*"hello")
        self.assertEqual(self.send("up"), "hello")

    def test_box_is_closed_after_sending(self):
        self.send("a")
        self.assertTrue(self.ui.output.text.rstrip().endswith(f"{inkling_chat_ui.ACCENT}>{inkling_chat_ui.RESET} {inkling_chat_ui.DIM}a{inkling_chat_ui.RESET}"))

    def test_empty_enter_leaves_no_blank_line(self):
        self.assertEqual(self.send(), "")
        written = self.ui.output.text
        self.assertTrue(written.startswith("\n"))
        self.assertIn("\x1b[2A", written[written.rindex("commands"):])

    def test_panel_is_erased_by_the_next_line(self):
        self.send(*"/help")
        self.ui.panel("Commands", "one\ntwo")
        rows = 1 + 2 + 3
        self.assertEqual(self.ui.transient, rows)
        self.send(*"hi")
        self.assertIn(f"\x1b[{1 + 1 + rows}A", self.ui.output.text)
        self.assertEqual(self.ui.transient, 0)

    def test_key_is_masked_when_shown(self):
        self.send(*"/key tvly-secret")
        sent = self.ui.output.text
        self.assertNotIn("tvly-secret", plain(sent[sent.rindex("\x1b[J"):]))

    def test_ctrl_c_clears_text_then_quits(self):
        self.assertEqual(self.send("a", "interrupt", *"b"), "b")
        with self.assertRaises(KeyboardInterrupt):
            self.send("interrupt")

    def test_long_notes_wrap_with_an_indent(self):
        self.ui.output.text = ""
        self.ui.info("word " * 30)
        lines = plain(self.ui.output.text).splitlines()
        self.assertGreater(len(lines), 1)
        self.assertTrue(lines[1].startswith("      "))
        self.assertLessEqual(max(map(len, lines)), 40)


class PlainNumbers(unittest.TestCase):
    def test_a_plain_number_is_not_shown_as_a_sum(self):
        lines, _ = inkling_chat.work_out([{"working": "one second", "expression": "1"}, "2 * 3"])
        self.assertEqual(lines, ["2 * 3 = 6"])


class SavedChat(unittest.TestCase):
    def test_chat_survives_a_restart_and_keeps_only_the_latest(self):
        path = Path(tempfile.mkdtemp()) / "memory.db"
        messages = [{"role": "user", "content": f"message {i}"} for i in range(inkling_chat.MAX_HISTORY + 5)]
        inkling_chat.Memory(path).save_chat(messages)
        self.assertEqual(inkling_chat.Memory(path).chat(), messages[-inkling_chat.MAX_HISTORY:])


class Commands(unittest.TestCase):
    """A code change that breaks these commands is thrown away."""

    def setUp(self):
        self.calls = []
        for name in ("improve", "improve_code", "undo"):
            self.record(name)
        # Commands that ask the model, like /think, are recorded instead of calling the model.
        original = inkling_chat.answer
        inkling_chat.answer = lambda memory, history, line, ui, **kwargs: self.calls.append(("answer", line, kwargs))
        self.addCleanup(setattr, inkling_chat, "answer", original)

    def record(self, name):
        original = getattr(inkling_improve, name)
        setattr(inkling_improve, name, lambda *args, **kwargs: self.calls.append(name))
        self.addCleanup(setattr, inkling_improve, name, original)

    def run_command(self, line):
        ui = FakeUI()
        memory = inkling_chat.Memory(Path(tempfile.mkdtemp()) / "memory.db")
        result = inkling_chat.handle_command(line, memory, [], ui)
        return result, " ".join(ui.messages)

    def test_quit_ends_the_chat(self):
        self.assertFalse(self.run_command("/quit")[0])
        self.assertTrue(self.run_command("/notes")[0])

    def test_improve_commands_still_reach_improve(self):
        self.run_command("/improve be a bit funnier")
        self.run_command("/improve code add a thing")
        self.run_command("/undo")
        self.assertEqual(self.calls, ["improve", "improve_code", "undo"])

    def test_every_command_runs(self):
        """Commands added by /improve code get run here, with memory in a temporary folder."""
        tree = ast.parse((ROOT / "inkling_chat.py").read_text(encoding="utf-8"))
        function = inkling_improve.functions_in(tree)["handle_command"]
        commands = {
            node.comparators[0].value
            for node in ast.walk(function)
            if isinstance(node, ast.Compare) and isinstance(node.comparators[0], ast.Constant)
            and isinstance(node.comparators[0].value, str) and node.comparators[0].value.startswith("/")
        }
        for command in commands - {"/quit", "/exit"}:
            for line in (command, f"{command} 1", f"{command} word"):
                self.run_command(line)

    def test_clear_also_forgets_the_saved_chat(self):
        memory = inkling_chat.Memory(Path(tempfile.mkdtemp()) / "memory.db")
        memory.save_chat([{"role": "user", "content": "my board is an ESP32"}])
        inkling_chat.handle_command("/clear", memory, [], FakeUI())
        self.assertEqual(memory.chat(), [])

    def test_think_asks_with_thinking_on(self):
        self.run_command("/think why does my button read twice?")
        self.assertEqual(self.calls, [("answer", "why does my button read twice?", {"think": True})])
        text = self.run_command("/think")[1]
        self.assertIn("/think", text)

    def test_unknown_commands_do_not_dump_the_help(self):
        text = self.run_command("/bogus")[1]
        self.assertIn("/bogus", text)
        self.assertNotIn("/forget", text)

    def test_vague_improve_requests_get_an_example_instead(self):
        for line in ("/improve", "/improve code", "/improve WHAT", "/improve code what", "/improve code WHAT"):
            text = self.run_command(line)[1]
            self.assertIn("/improve code add", text, line)
        self.assertEqual(self.calls, [])

    def test_help_explains_placeholders_with_examples(self):
        text = self.run_command("/help")[1]
        self.assertNotIn("WHAT", text)
        self.assertIn("/improve code <change>", text)
        self.assertIn("/improve code add a /count", text)

    def test_help_lists_commands(self):
        text = self.run_command("/help")[1]
        for command in ("/notes", "/forget", "/clear", "/improve", "/undo", "/key", "/quit"):
            self.assertIn(command, text)

    def test_key_is_saved_and_never_shown(self):
        result, text = self.run_command("/key tvly-secret")
        self.addCleanup(inkling_chat.TAVILY_KEY_FILE.unlink, missing_ok=True)
        self.assertEqual(inkling_chat.tavily_key(), "tvly-secret")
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
    def apply(self, name, code, source=SOURCE, file="inkling_chat_ui.py"):
        return inkling_improve.apply_change(source, file, name, code)

    def rejects(self, name, code, source=SOURCE, file="inkling_chat_ui.py"):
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
            source = (ROOT / "inkling_chat.py").read_text(encoding="utf-8")
            short = name
            self.rejects(name, f"def {short}(*args):\n    return 1\n", source, "inkling_chat.py")

    def test_cannot_shadow_imports_or_constants(self):
        self.rejects("re", "def re():\n    return 1\n")
        self.rejects("LIMIT", "def LIMIT():\n    return 1\n")
        self.rejects("Thing", "def Thing():\n    return 1\n")

    def test_refuses_risky_code(self):
        for body in (
            "import os", "from pathlib import Path", "eval('1')", "exec('1')", "open('x')", "os.remove('x')",
            "subprocess.run('x')", "getattr(text, 'x')", "text.__class__", "global LIMIT", "sys.modules",
            "inkling_improve.undo", "tavily_key()", "http_get('http://x')", "text.value = 1",
        ):
            self.rejects("editable", f"def editable(text):\n    {body}\n")

    def test_commands_cannot_read_the_search_key(self):
        source = (ROOT / "inkling_chat.py").read_text(encoding="utf-8")
        function = inkling_improve.functions_in(ast.parse(source))["handle_command"]
        text = ast.get_source_segment(source, function)
        for leak in ("TAVILY_KEY_FILE.read_text()", "tavily_key()", "os.environ"):
            with self.assertRaises(ValueError):
                self.apply(
                    "handle_command",
                    text.replace("    return True\n", f"    ui.info({leak})\n    return True\n"),
                    source, "inkling_chat.py",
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


class ImproveResearch(unittest.TestCase):
    def setUp(self):
        for name in ("plan_search", "look_up"):
            self.addCleanup(setattr, inkling_chat, name, getattr(inkling_chat, name))

    def research(self):
        ui = ChatUI([])
        return inkling_chat.improve_research("add the latest version", ui), ui

    def test_no_search_when_none_is_needed(self):
        inkling_chat.plan_search = lambda history, text, rows: ""
        self.assertEqual(self.research()[0], ("", ""))

    def test_returns_what_it_found(self):
        inkling_chat.plan_search = lambda history, text, rows: "query"
        inkling_chat.look_up = lambda query, question: ("page text", "https://x.org")
        self.assertEqual(self.research()[0], ("page text", "https://x.org"))

    def test_a_failed_search_does_not_stop_the_change(self):
        def failing(query, question):
            raise RuntimeError("no results")

        inkling_chat.plan_search = lambda history, text, rows: "query"
        inkling_chat.look_up = failing
        result, ui = self.research()
        self.assertEqual(result, ("", ""))
        self.assertIn("Couldn't search", " ".join(ui.messages))

    def test_web_text_is_labelled_and_memory_never_enters(self):
        section = inkling_improve.reference_section("x" * 9000)
        self.assertIn("information only", section)
        self.assertLess(len(section), inkling_improve.MAX_REFERENCE_CHARS + 300)
        self.assertEqual(inkling_improve.reference_section(""), "")


class ImproveCodeFlow(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "inkling_chat_ui.py").write_text("def show():\n    return 1\n", encoding="utf-8")
        (self.root / "inkling_chat.py").write_text("def ask():\n    return 1\n", encoding="utf-8")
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
        return inkling_improve.improve_code("show 2", ui, lambda messages: reply, self.root, self.stub_run(passed))

    def code(self):
        return (self.root / "inkling_chat_ui.py").read_text(encoding="utf-8")

    def test_applied_after_y_and_tests(self):
        ui = FakeUI("y")
        self.assertTrue(self.improve(ui))
        self.assertIn("return 2", self.code())
        self.assertEqual(self.test_runs, 1)
        self.assertIn("Mino improve: code:", run_git(self.root, "log", "-1", "--format=%s"))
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
        (self.root / "inkling_chat_ui.py").write_text("def show():\n    return 1\n\n\ndef keep():\n    return 5\n", encoding="utf-8")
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
        result = inkling_improve.improve_code(
            "show 2", FakeUI("y"), lambda messages: replies.pop(0), self.root, self.stub_run(True)
        )
        self.assertTrue(result)
        self.assertEqual(replies, [])

    def test_repeated_imports_are_ignored_but_new_ones_are_not(self):
        (self.root / "inkling_chat.py").write_text("from datetime import date\n\n\ndef ask():\n    return 1\n", encoding="utf-8")
        repeated = "```python\nfrom datetime import date\n\n\ndef show():\n    return date.today()\n```"
        self.assertEqual(inkling_improve.functions_in_reply(repeated, self.root)[0][1], "show")
        with self.assertRaises(ValueError):
            inkling_improve.functions_in_reply("```python\nimport os\n\n\ndef show():\n    return 2\n```", self.root)

    def test_new_helpers_go_in_inkling_chat_py(self):
        reply = "```python\ndef helper():\n    return 3\n\n\ndef show():\n    return helper()\n```"
        changes = inkling_improve.functions_in_reply(reply, self.root)
        self.assertEqual([c[:2] for c in changes], [("inkling_chat.py", "helper"), ("inkling_chat_ui.py", "show")])

    def test_a_reply_with_no_code_changes_nothing(self):
        ui = FakeUI("y")
        self.assertFalse(self.improve(ui, reply="Sorry, I can't do that."))
        self.assertEqual(ui.asked, 0)

    def test_undo_takes_it_back(self):
        self.improve(FakeUI("y"))
        self.assertTrue(inkling_improve.undo(FakeUI(), self.root))
        self.assertIn("return 1", self.code())

    def test_the_web_page_is_named_before_you_decide(self):
        ui = FakeUI("n")
        inkling_improve.improve_code(
            "show 2", ui, lambda messages: "```python\ndef show():\n    return 2\n```", self.root,
            self.stub_run(True), lambda request: ("page", "https://x.org/page"),
        )
        self.assertIn("https://x.org/page", " ".join(ui.messages))
        self.assertEqual(self.test_runs, 0)

    def test_web_text_reaches_the_model_only_when_found(self):
        seen = []
        chat = lambda messages: seen.append(messages[0]["content"]) or ""
        inkling_improve.propose_code("show 2", self.root, chat)
        inkling_improve.propose_code("show 2", self.root, chat, "a web page")
        self.assertNotIn("Reference from the web", seen[0])
        self.assertIn("a web page", seen[1])
        self.assertNotIn("From your memory", seen[1])


class ImproveFlow(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.original = {"personality": ["You are Mino."], "facts": [{"when": "name", "fact": "A fact."}]}
        self.write(self.original)
        run_git(self.root, "init", "-b", "main")
        run_git(self.root, "config", "user.name", "Test")
        run_git(self.root, "config", "user.email", "test@example.com")
        run_git(self.root, "add", "-A")
        run_git(self.root, "commit", "-m", "start")

    def write(self, persona):
        (self.root / "persona.json").write_text(inkling_improve.persona_text(persona), encoding="utf-8")

    def saved(self):
        return json.loads((self.root / "persona.json").read_text(encoding="utf-8"))

    def changed(self):
        return {**self.original, "personality": ["You are Mino, and you love puns."]}

    def improve(self, ui, proposal=None, passed=True):
        proposal = proposal or self.changed()
        return inkling_improve.improve(
            "love puns", ui, lambda prompt, schema: proposal, self.root, lambda copy: (passed, "test failed")
        )

    def test_approved_change_is_applied_and_committed(self):
        ui = FakeUI("y")
        self.assertTrue(self.improve(ui))
        self.assertEqual(self.saved(), self.changed())
        self.assertIn("Mino improve: love puns", run_git(self.root, "log", "-1", "--format=%s"))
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
        self.assertTrue(inkling_improve.undo(FakeUI(), self.root))
        self.assertEqual(self.saved(), self.original)

    def test_undo_leaves_other_commits_alone(self):
        ui = FakeUI()
        self.assertFalse(inkling_improve.undo(ui, self.root))
        self.assertEqual(self.saved(), self.original)

    def test_the_web_page_is_named_before_you_decide(self):
        ui = FakeUI("n")
        inkling_improve.improve(
            "love puns", ui, lambda prompt, schema: self.changed(), self.root,
            lambda copy: (True, ""), lambda request: ("page", "https://x.org/page"),
        )
        self.assertIn("https://x.org/page", " ".join(ui.messages))

    def test_memory_never_enters_the_prompt(self):
        seen = []
        inkling_improve.propose("love puns", "{}", lambda prompt, schema: seen.append(prompt))
        self.assertNotIn("From your memory", seen[0])


if __name__ == "__main__":
    unittest.main()
