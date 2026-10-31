"""The terminal look of Moose: banner, input box, thinking animation and wrapped replies."""
import atexit
import ctypes
import random
import shutil
import sys
import threading
import time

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

    def read_line(self):
        """Draw the input box, read a line, then replace the box with the sent message."""
        inner = width() - 2
        self.output.write(
            f"{SHOW_CURSOR}\n{DIM}╭{'─' * inner}╮{RESET}\n"
            f"{DIM}│{RESET}\x1b[{inner + 2}G{DIM}│{RESET}\n"
            f"{DIM}╰{'─' * inner}╯{RESET}\n"
            f"{DIM}  /help for commands{RESET}"
            f"\x1b[2A\r{DIM}│{RESET} {ACCENT}>{RESET} "
        )
        line = input().strip()
        rows = (len(line) + 4) // (inner + 2) + 1
        self.output.write(f"\x1b[{rows + 1}A\r\x1b[J")
        if line:
            shown = "/key ••••••••" if line.startswith("/key ") else line
            self.output.write(f"{ACCENT}>{RESET} {DIM}{shown}{RESET}\n")
        return line

    def info(self, text):
        self.output.write("".join(f"  {DIM}{line}{RESET}\n" for line in text.splitlines()))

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
        elif name == "learning":
            self.spinner.start("Taking notes")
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
