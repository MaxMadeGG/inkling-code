"""The terminal look of Moose: banner, input box, thinking animation and wrapped replies."""
import atexit
import ctypes
import ctypes.wintypes
import random
import shutil
import sys
import textwrap
import threading
import time
from contextlib import contextmanager

RESET = "\x1b[0m"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"
BOLD = "\x1b[1m"
DIM = "\x1b[38;2;130;130;130m"
ACCENT = "\x1b[38;2;214;150;80m"
GREEN = "\x1b[38;2;110;190;120m"
YELLOW = "\x1b[38;2;230;190;90m"
RED = "\x1b[38;2;230;110;100m"

PALETTE = {
    "a": (222, 196, 150),  # antlers
    "b": (128, 84, 48),  # head
    "c": (168, 118, 74),  # muzzle
    "e": (20, 16, 12),  # eyes
}
MOOSE_TINY = (
    "a.a.....a.a",
    ".aaaabaaaa.",
    "...bebeb...",
    "....ccc....",
)
MOOSE_BIG = (
    "aa.a.....a.aa",
    ".aaa.....aaa.",
    "..aaaa.aaaa..",
    "....bbbbb....",
    "....bebeb....",
    "....bbbbb....",
    ".....ccc.....",
    ".....cec.....",
)
SPINNER = "░▒▓█▓▒"
THINKING_WORDS = ("Thinking", "Grazing", "Foraging", "Pondering", "Wandering the woods", "Sniffing around")


def supports_ui():
    """True in a real console that understands colour codes, False when piped."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return False
    if sys.platform != "win32":
        return True
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-11)
    mode = ctypes.c_uint32()
    if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        return False
    return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))


def colour(pixel, background=False):
    red, green, blue = PALETTE[pixel]
    return f"\x1b[{48 if background else 38};2;{red};{green};{blue}m"


def draw_sprite(rows):
    """Turn pixel rows into text lines, two pixels high per line."""
    lines = []
    for top_row, bottom_row in zip(rows[::2], rows[1::2]):
        line = ""
        for top, bottom in zip(top_row, bottom_row):
            if top == "." and bottom == ".":
                line += " "
            elif bottom == ".":
                line += f"{colour(top)}▀{RESET}"
            elif top == ".":
                line += f"{colour(bottom)}▄{RESET}"
            else:
                line += f"{colour(top)}{colour(bottom, True)}▀{RESET}"
        lines.append(line)
    return lines


def width():
    return max(shutil.get_terminal_size().columns - 1, 40)


class LineEdit:
    """The text being typed and where the cursor is. Knows nothing about the terminal."""

    def __init__(self, history=()):
        self.history = list(history)
        self.browsing = len(self.history)
        self.chars = []
        self.position = 0

    @property
    def text(self):
        # Emoji arrive from Windows as two halves, joined here.
        return "".join(self.chars).encode("utf-16", "surrogatepass").decode("utf-16", "replace")

    def set_text(self, text):
        self.chars = list(text)
        self.position = len(self.chars)

    def press(self, key):
        if len(key) == 1:
            self.chars.insert(self.position, key)
            self.position += 1
        elif key == "backspace" and self.position:
            self.position -= 1
            del self.chars[self.position]
        elif key == "delete" and self.position < len(self.chars):
            del self.chars[self.position]
        elif key == "left":
            self.position = max(self.position - 1, 0)
        elif key == "right":
            self.position = min(self.position + 1, len(self.chars))
        elif key == "home":
            self.position = 0
        elif key == "end":
            self.position = len(self.chars)
        elif key in ("escape", "interrupt"):
            self.set_text("")
        elif key in ("up", "down"):
            self.browse(-1 if key == "up" else 1)

    def browse(self, step):
        target = self.browsing + step
        if 0 <= target <= len(self.history):
            self.browsing = target
            self.set_text(self.history[target] if target < len(self.history) else "")

    def layout(self, total):
        """Returns (lines, cursor_row, cursor_column) for a box this many columns wide."""
        room = max(total - 6, 10)
        lines = ["".join(self.chars[start:start + room]) for start in range(0, len(self.chars), room)] or [""]
        row, column = divmod(self.position, room)
        if row == len(lines):
            lines.append("")
        return lines, row, column


class KeyEvent(ctypes.Structure):
    _fields_ = [
        ("down", ctypes.wintypes.BOOL),
        ("repeat", ctypes.wintypes.WORD),
        ("virtual_key", ctypes.wintypes.WORD),
        ("scan_code", ctypes.wintypes.WORD),
        ("character", ctypes.wintypes.WCHAR),
        ("control_state", ctypes.wintypes.DWORD),
    ]


class InputRecord(ctypes.Structure):
    _fields_ = [("type", ctypes.wintypes.WORD), ("key", KeyEvent)]


class WindowsKeyboard:
    """Reads the console's key events. msvcrt can't tell an arrow key from a typed à."""

    KEY_EVENT = 1
    PROCESSED_INPUT = 1

    def __init__(self):
        self.kernel32 = ctypes.windll.kernel32
        self.handle = self.kernel32.GetStdHandle(-10)

    @contextmanager
    def raw(self):
        """Lets Ctrl+C arrive as a key while typing. It stops a reply as normal afterwards."""
        mode = ctypes.wintypes.DWORD()
        changed = self.kernel32.GetConsoleMode(self.handle, ctypes.byref(mode))
        if changed:
            self.kernel32.SetConsoleMode(self.handle, mode.value & ~self.PROCESSED_INPUT)
        try:
            yield
        finally:
            if changed:
                self.kernel32.SetConsoleMode(self.handle, mode.value)

    def read(self):
        """Wait for a key press. Returns (virtual_key, character)."""
        record = InputRecord()
        count = ctypes.wintypes.DWORD()
        while True:
            if not self.kernel32.ReadConsoleInputW(self.handle, ctypes.byref(record), 1, ctypes.byref(count)):
                raise EOFError
            if record.type == self.KEY_EVENT and record.key.down:
                return record.key.virtual_key, record.key.character

    def waiting(self):
        """True if another key press is queued, as it is during a paste."""
        records = (InputRecord * 64)()
        count = ctypes.wintypes.DWORD()
        self.kernel32.PeekConsoleInputW(self.handle, records, 64, ctypes.byref(count))
        return any(r.type == self.KEY_EVENT and r.key.down for r in records[:count.value])


keyboard = WindowsKeyboard() if sys.platform == "win32" else None
VIRTUAL_KEYS = {
    0x08: "backspace", 0x0D: "enter", 0x1B: "escape", 0x23: "end", 0x24: "home", 0x25: "left",
    0x26: "up", 0x27: "right", 0x28: "down", 0x2E: "delete",
}
CHARACTER_KEYS = {"\x03": "interrupt", "\x08": "backspace", "\r": "enter", "\x1b": "escape"}


def keys_waiting():
    return keyboard.waiting()


def read_key():
    """Returns one character, or a name such as "enter" or "left"."""
    virtual_key, character = keyboard.read()
    name = VIRTUAL_KEYS.get(virtual_key) or CHARACTER_KEYS.get(character)
    if name == "enter" and keyboard.waiting():
        return " "  # More keys waiting means this is a pasted line break.
    if name:
        return name
    return character if character.isprintable() or "\ud800" <= character <= "\udfff" else ""


class Output:
    def __init__(self):
        self.lock = threading.Lock()

    def write(self, text):
        with self.lock:
            sys.stdout.write(text)
            sys.stdout.flush()


class Spinner:
    """Animated status line, drawn from a background thread."""

    def __init__(self, output):
        self.output = output
        self.thread = None
        self.running = False

    def start(self, label):
        self.stop()
        self.label = label
        self.running = True
        self.thread = threading.Thread(target=self.animate, daemon=True)
        self.thread.start()

    def animate(self):
        started = time.monotonic()
        frame = 0
        while self.running:
            seconds = int(time.monotonic() - started)
            self.output.write(
                f"\r\x1b[2K  {ACCENT}{SPINNER[frame % len(SPINNER)]}{RESET} "
                f"{ACCENT}{self.label}…{RESET} {DIM}({seconds}s){RESET}"
            )
            frame += 1
            time.sleep(0.12)
        self.output.write("\r\x1b[2K")

    def stop(self):
        if self.running:
            self.running = False
            self.thread.join()


class ChatUI:
    def __init__(self):
        self.output = Output()
        self.spinner = Spinner(self.output)
        self.column = 0
        self.word = ""
        self.gap = ""
        self.replying = False
        self.after_search = False
        self.history = []
        self.box_up = 0
        self.echoed = 1
        self.transient = 0
        atexit.register(self.output.write, SHOW_CURSOR)

    def banner(self, facts):
        sprite = draw_sprite(MOOSE_BIG)
        text = [f"{BOLD}Welcome to Moose!{RESET}"] + [f"{DIM}{fact}{RESET}" for fact in facts]
        inner = min(width(), 64) - 2
        self.output.write(f"{DIM}╭{'─' * inner}╮{RESET}\n")
        for index, art in enumerate(sprite):
            line = text[index] if index < len(text) else ""
            plain = line.replace(BOLD, "").replace(DIM, "").replace(RESET, "")
            padding = " " * max(inner - 17 - len(plain), 0)
            self.output.write(f"{DIM}│{RESET}  {art}  {line}{padding}{DIM}│{RESET}\n")
        self.output.write(f"{DIM}╰{'─' * inner}╯{RESET}\n")

    def draw_box(self, edit):
        """Redraw the input box in place, sized to fit the text."""
        total = width()
        lines, row, column = edit.layout(total)
        drawn = HIDE_CURSOR + (f"\x1b[{self.box_up}A" if self.box_up else "") + "\r\x1b[J"
        drawn += f"{DIM}╭{'─' * (total - 2)}╮{RESET}\n"
        for index, line in enumerate(lines):
            marker = f"{ACCENT}>{RESET}" if index == 0 else " "
            drawn += f"{DIM}│{RESET} {marker} {line}\x1b[{total}G{DIM}│{RESET}\n"
        drawn += f"{DIM}╰{'─' * (total - 2)}╯{RESET}\n{DIM}  /help for commands{RESET}"
        drawn += f"\x1b[{len(lines) + 1 - row}A\r\x1b[{column + 5}G{SHOW_CURSOR}"
        self.box_up = row + 1
        self.output.write(drawn)

    def read_line(self):
        """Read a line in the input box, then replace the box with the sent message."""
        if not keyboard:
            return input("> ").strip()
        edit = LineEdit(self.history)
        self.box_up = 0
        self.output.write("\n")
        self.draw_box(edit)
        with keyboard.raw():
            while True:
                key = read_key()
                if key == "enter":
                    break
                if key == "interrupt" and not edit.text:
                    self.close_box(self.box_up)
                    raise KeyboardInterrupt
                edit.press(key)
                if not keys_waiting():
                    self.draw_box(edit)
        return self.submit(edit.text.strip())

    def submit(self, line):
        up = self.box_up
        if self.transient or not line:
            up += 1 + self.transient
        if not line:
            up += 1 if self.transient else 0
        self.transient = 0
        self.close_box(up)
        if not line:
            return line
        self.history.append(line)
        shown = "/key ••••••••" if line.startswith("/key ") else line
        self.echoed = len(shown) // (width() + 1) + 1
        self.output.write(f"{ACCENT}>{RESET} {DIM}{shown}{RESET}\n")
        return line

    def close_box(self, up):
        self.output.write(HIDE_CURSOR + (f"\x1b[{up}A" if up else "") + "\r\x1b[J")

    def panel(self, title, text):
        """A box that disappears, with its command, when the next line is sent."""
        total = min(width(), 72)
        lines = text.splitlines()
        drawn = f"{DIM}╭─{RESET} {BOLD}{title}{RESET} {DIM}{'─' * max(total - len(title) - 5, 0)}╮{RESET}\n"
        for line in lines:
            drawn += f"{DIM}│{RESET} {line[:total - 4]}\x1b[{total}G{DIM}│{RESET}\n"
        drawn += f"{DIM}╰{'─' * (total - 2)}╯{RESET}\n{DIM}  Enter closes this{RESET}\n"
        self.output.write(drawn)
        self.transient = self.echoed + len(lines) + 3

    def info(self, text):
        for line in text.splitlines():
            for piece in textwrap.wrap(line, width() - 2, subsequent_indent="    ") or [""]:
                self.output.write(f"  {DIM}{piece}{RESET}\n")

    def working(self, label):
        self.output.write(HIDE_CURSOR)
        self.spinner.start(label)

    def done(self):
        self.spinner.stop()

    def diff(self, lines):
        colours = {"+": GREEN, "-": RED}
        for line in lines:
            self.output.write(f"  {colours.get(line[:1], DIM)}{line}{RESET}\n")

    def confirm(self, question):
        self.output.write(f"{SHOW_CURSOR}\n  {ACCENT}{question}{RESET} ")
        return input().strip().lower()

    def begin(self):
        self.column = 0
        self.word = self.gap = ""
        self.replying = False
        self.after_search = False
        self.output.write(f"{HIDE_CURSOR}\n")
        self.spinner.start(random.choice(THINKING_WORDS))

    def start_reply(self):
        self.spinner.stop()
        self.replying = True
        gap = "\n" if self.after_search else ""
        self.output.write(gap + "".join(f"  {line}\n" for line in draw_sprite(MOOSE_TINY)) + "  ")
        self.column = 2

    def flush_word(self):
        if not self.word:
            return
        if self.column + len(self.gap) + len(self.word) > width() and self.column > 2:
            self.output.write("\n  ")
            self.column = 2
            self.gap = ""
        self.output.write(self.gap + self.word)
        self.column += len(self.gap) + len(self.word)
        self.word = self.gap = ""

    def on_text(self, chunk):
        if not self.replying:
            chunk = chunk.lstrip()
            if not chunk:
                return
            self.start_reply()
        for character in chunk.replace("**", ""):
            if character == "\n":
                self.flush_word()
                self.output.write("\n  ")
                self.column = 2
                self.gap = ""
            elif character == " ":
                self.flush_word()
                self.gap += " "
            else:
                self.word += character

    def end_reply(self):
        self.flush_word()
        if self.replying:
            self.output.write("\n")
            self.replying = False

    def on_tool(self, name, detail):
        self.spinner.stop()
        self.end_reply()
        if name == "searching":
            self.output.write(f"  {GREEN}●{RESET} {BOLD}Search{RESET}{DIM}({detail[:width() - 16]}){RESET}\n")
            self.after_search = True
            self.spinner.start("Reading the results")
        elif name == "calculating":
            self.output.write(f"  {GREEN}●{RESET} {BOLD}Calculate{RESET}{DIM}({detail[:width() - 19]}){RESET}\n")
            self.spinner.start("Thinking")
        elif name == "learning":
            self.spinner.start("Taking notes")
        elif name == "thinking":
            self.spinner.start("Thinking hard, this can take 5-10 minutes")
        elif name == "warning":
            self.output.write(f"  {YELLOW}! {detail}{RESET}\n")

    def finish(self, learned):
        self.spinner.stop()
        self.end_reply()
        if learned:
            self.output.write(f"  {GREEN}●{RESET} {DIM}Learned {learned} new fact(s){RESET}\n")

    def stopped(self):
        self.spinner.stop()
        self.end_reply()
        self.output.write(f"  {DIM}(stopped){RESET}\n")


class PlainUI:
    """Plain text for pipes and scripts."""

    def panel(self, title, text):
        print(text)

    def banner(self, facts):
        print("Moose is ready. " + " ".join(facts))

    def read_line(self):
        return input("\nYou: ").strip()

    def info(self, text):
        print(text)

    def working(self, label):
        print(f"{label}...", flush=True)

    def done(self):
        pass

    def diff(self, lines):
        print("\n".join(lines))

    def confirm(self, question):
        return input(f"{question} ").strip().lower()

    def begin(self):
        print("\nMoose: ", end="", flush=True)

    def on_text(self, chunk):
        print(chunk, end="", flush=True)

    def on_tool(self, name, detail):
        if name != "learning":
            print(f"\n  [{name}: {detail[:70]}]", flush=True)

    def finish(self, learned):
        print(f"\n  [learned {learned} new fact(s)]" if learned else "")

    def stopped(self):
        print("\n(stopped)")
