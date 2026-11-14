"""Moose on the desktop: a pixel moose that walks along the taskbar.

Click it to talk. Answers come from moose.ask, so memory, web search, datasheet
reading, the number check and the safety rules are the same as in the terminal.

The moose and its small windows never take keyboard focus, so it can't steal
what you're typing. Only the chat bubble does, and only after you click.
"""
import ctypes
import queue
import random
import sys
import threading
import time
import tkinter as tk
import traceback
import urllib.error
from ctypes import wintypes

import moose

TICK_MS = 50
SPRITE_W, SPRITE_H = 34, 28
TRANSPARENT = "#ff00fe"
GRAVITY = 2
LAND_TICKS = 14
SLEEP_AFTER = 180
DRAG_START = 5
BUBBLE_W, BUBBLE_H = 420, 340  # At 100% screen scaling.
QUIP_MS = 2600
MENU_MS = 4000

BROWN = "#7a4a26"
DARK = "#4d2c14"
LIGHT = "#9a6536"
MUZZLE = "#c29a6b"
ANTLER = "#e0c690"
BLACK = "#1c1208"
WHITE = "#ffffff"
SNORE = "#3f6fb0"

PAPER = "#fff6e5"
FIELD = "#fffdf8"
HINT = "#8a7358"
INK = "#3a2412"
WARNING = "#b3261e"

LANDING = (
    "Oof.",
    "Not rated for that drop.",
    "That voided my warranty.",
    "I felt that in my solder joints.",
    "Should've added a pull-up.",
)
WAKING = (
    "I was NOT asleep.",
    "Just running a low power mode.",
    "Who pressed reset?",
    "Brownout. Back now.",
)


def paint(legs=(0, 0, 0, 0), drop=0, nod=0, eye="open", splay=0, lying=False, dots=0, snore=0):
    """Draw one moose facing right. Returns rows of colours, None where it's see-through."""
    grid = [[None] * SPRITE_W for _ in range(SPRITE_H)]

    def rect(x, y, width, height, colour):
        for row in range(max(y, 0), min(y + height, SPRITE_H)):
            for column in range(max(x, 0), min(x + width, SPRITE_W)):
                grid[row][column] = colour

    if not lying:
        for index, x in enumerate((7, 10, 19, 22)):
            shift = -splay if index < 2 else splay
            bottom = SPRITE_H - 1 - legs[index]
            colour = DARK if index in (0, 2) else BROWN
            rect(x + shift, 22 + drop, 2, bottom - 22 - drop, colour)
            rect(x + shift, bottom, 2, 1, BLACK)

    rect(4, 14 + drop, 2, 3, DARK)
    rect(5, 15 + drop, 2, 5, BROWN)
    rect(6, 14 + drop, 20, 8, BROWN)
    rect(8, 14 + drop, 15, 1, LIGHT)
    rect(7, 20 + drop, 18, 2, DARK)
    rect(18, 12 + drop, 7, 3, BROWN)
    rect(23, 10 + nod, 4, 8 + drop - nod, BROWN)

    rect(19, 3 + nod, 9, 2, ANTLER)
    for x in (19, 22, 25):
        rect(x, 1 + nod, 1, 2, ANTLER)
    rect(27, 2 + nod, 1, 1, ANTLER)
    rect(23, 5 + nod, 2, 3, ANTLER)

    rect(24, 7 + nod, 2, 2, DARK)
    rect(25, 8 + nod, 6, 5, BROWN)
    rect(29, 9 + nod, 4, 5, MUZZLE)
    rect(31, 10 + nod, 1, 1, BLACK)
    rect(29, 13 + nod, 4, 1, DARK)
    rect(27, 13 + nod, 2, 3, DARK)

    if eye == "closed":
        rect(26, 10 + nod, 3, 1, BLACK)
    elif eye == "wide":
        rect(26, 8 + nod, 3, 3, WHITE)
        rect(27, 9 + nod, 1, 1, BLACK)
    else:
        rect(27, 9 + nod, 2, 2, BLACK)
        rect(27, 9 + nod, 1, 1, WHITE)

    for index in range(dots):
        rect(8 + index * 4, 9, 2, 2, BLACK)

    if snore:
        rect(17, 8, 4, 1, SNORE)
        rect(19, 9, 1, 1, SNORE)
        rect(18, 10, 1, 1, SNORE)
        rect(17, 11, 4, 1, SNORE)
    if snore > 1:
        rect(23, 2, 5, 1, SNORE)
        rect(26, 3, 1, 1, SNORE)
        rect(25, 4, 1, 1, SNORE)
        rect(24, 5, 1, 1, SNORE)
        rect(23, 6, 5, 1, SNORE)
    return grid


def sprites():
    """Every pose by name, facing right."""
    return {
        "stand": paint(),
        "blink": paint(eye="closed"),
        "walk0": paint(legs=(0, 2, 2, 0)),
        "walk1": paint(drop=-1),
        "walk2": paint(legs=(2, 0, 0, 2)),
        "walk3": paint(drop=-1),
        "held": paint(eye="wide", splay=2, legs=(1, 2, 1, 2)),
        "land": paint(drop=3, nod=3, eye="closed", splay=1),
        "sleep0": paint(drop=6, nod=12, eye="closed", lying=True, snore=1),
        "sleep1": paint(drop=6, nod=12, eye="closed", lying=True, snore=2),
        "think0": paint(nod=-1, dots=1),
        "think1": paint(nod=-1, dots=2),
        "think2": paint(nod=-1, dots=3),
    }


class Body:
    """Where the moose is and what it's doing. No windows here, so tests can drive it."""

    def __init__(self, x, y, speed, rng=random):
        self.x, self.y = x, y
        self.speed = speed
        self.rng = rng
        self.state = "fall"
        self.facing = 1
        self.fall_speed = 0
        self.timer = 0
        self.ticks = 0

    def rest(self):
        self.state = "stand"
        self.timer = self.rng.randint(30, 120)

    def pick_up(self):
        self.state = "held"

    def move_to(self, x, y):
        self.x, self.y = x, y

    def drop(self):
        self.state = "fall"
        self.fall_speed = 0

    def step(self, left, right, floor, idle, busy=False, chatting=False):
        """Advance one tick. Returns "landed", "woke" or "" so the window can react."""
        self.ticks += 1
        if self.state == "held":
            return ""
        if self.state == "fall":
            self.fall_speed += GRAVITY
            self.y += self.fall_speed
            self.x = min(max(self.x, left), right)
            if self.y >= floor:
                self.y = floor
                self.state = "land"
                self.timer = LAND_TICKS
                return "landed"
            return ""

        self.y = floor
        self.x = min(max(self.x, left), right)
        if self.state == "land":
            self.timer -= 1
            if self.timer <= 0:
                self.rest()
        elif self.state == "sleep":
            if idle < 1 or busy:
                self.rest()
                return "woke"
        elif idle >= SLEEP_AFTER and not busy and not chatting:
            self.state = "sleep"
        elif busy or chatting:
            self.state = "stand"
            self.timer = 20
        elif self.state == "stand":
            self.timer -= 1
            if self.timer <= 0:
                self.state = "walk"
                self.timer = self.rng.randint(40, 160)
                self.facing = self.rng.choice((-1, 1))
        else:
            self.walk(left, right)
        return ""

    def walk(self, left, right):
        self.x += self.facing * self.speed
        if self.x <= left or self.x >= right:
            self.x = min(max(self.x, left), right)
            self.facing = -self.facing
        self.timer -= 1
        if self.timer <= 0:
            self.rest()

    def pose(self, busy=False):
        if self.state in ("held", "fall"):
            return "held"
        if self.state == "land":
            return "land"
        if self.state == "sleep":
            return f"sleep{self.ticks // 12 % 2}"
        if busy:
            return f"think{self.ticks // 8 % 3}"
        if self.state == "walk":
            return f"walk{self.ticks // 3 % 4}"
        return "blink" if self.ticks % 70 < 3 else "stand"


class PetUI:
    """Lets the terminal's commands, /improve included, talk through the chat bubble."""

    def __init__(self, questions, events):
        self.questions, self.events = questions, events

    def info(self, text):
        self.events.put(("info", text))

    def panel(self, title, text):
        self.events.put(("panel", text))

    def diff(self, lines):
        self.events.put(("panel", "\n".join(lines)))

    def working(self, label):
        self.events.put(("status", f"{label}..."))

    def done(self):
        self.events.put(("status", ""))

    def confirm(self, question):
        self.events.put(("confirm", question))
        return self.questions.get().strip().lower()

    def on_tool(self, kind, detail):
        if kind == "searching":
            self.working(f"Searching: {detail}")

    def stopped(self):
        self.done()


def brain(questions, events):
    """Answer questions one at a time. Memory stays on this thread, as SQLite requires."""
    memory = moose.Memory(moose.DATA_DIR / "memory.db")
    history = []
    ui = PetUI(questions, events)
    while True:
        line = questions.get()
        try:
            think = line.startswith("/think ") and bool(line[7:].strip())
            if think:
                line = line[7:].strip()
            elif line.startswith("/"):
                events.put(("finished",) if moose.handle_command(line, memory, history, ui) else ("quit",))
                continue
            history[:] = memory.chat()  # The terminal Moose may have added to it since.
            _, learned = moose.ask(
                memory,
                history,
                line,
                on_text=lambda text: events.put(("text", text)),
                on_tool=lambda kind, detail: events.put(("tool", kind, detail)),
                think=think,
            )
            memory.save_chat(history)
            events.put(("done", learned))
        except urllib.error.HTTPError as error:
            events.put(("error", f"Ollama error {error.code}. If the model is missing, run setup.bat."))
        except urllib.error.URLError:
            events.put(("error", "Can't reach Ollama. Start the Ollama app and try again."))
        except Exception as error:  # A dead thread would leave the moose thinking forever.
            events.put(("error", f"Something broke: {error}"))


class LastInput(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def seconds_idle():
    info = LastInput(ctypes.sizeof(LastInput))
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000


def work_area():
    """Left, top, right and bottom of the primary screen, leaving out the taskbar."""
    area = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(area), 0)
    return area.left, area.top, area.right, area.bottom


def never_take_focus(window):
    """Stop a window activating when shown or clicked, and keep it out of Alt-Tab.

    Tk only creates the real window the first time it's shown, and setting this any
    earlier silently does nothing. So show it once, invisibly and off screen, first.
    """
    user32 = ctypes.windll.user32
    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    gwl_exstyle, ws_ex_toolwindow, ws_ex_noactivate = -20, 0x80, 0x08000000
    window.attributes("-alpha", 0)
    window.geometry("+-30000+-30000")
    window.deiconify()
    window.update()
    handle = user32.GetParent(window.winfo_id())
    style = user32.GetWindowLongW(handle, gwl_exstyle)
    user32.SetWindowLongW(handle, gwl_exstyle, style | ws_ex_toolwindow | ws_ex_noactivate)
    window.withdraw()
    window.attributes("-alpha", 1)


def already_running():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    global _instance_lock
    _instance_lock = kernel32.CreateMutexW(None, False, "MoosePetOneInstance")
    return ctypes.get_last_error() == 183


def small_window(parent):
    window = tk.Toplevel(parent)
    window.withdraw()
    window.overrideredirect(True)
    window.attributes("-topmost", True)
    never_take_focus(window)
    return window


class Chat:
    """The speech bubble you talk to Moose in."""

    def __init__(self, pet):
        self.pet = pet
        self.busy = False
        self.answer_start = None
        self.window = window = tk.Toplevel(pet.root)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        window.configure(bg=INK, padx=3, pady=3)

        top = tk.Frame(window, bg=INK)
        top.pack(fill="x")
        tk.Label(top, text=" Moose", bg=INK, fg=PAPER, font=("Segoe UI", 10, "bold")).pack(side="left")
        close = tk.Label(top, text=" ✕ ", bg=INK, fg=PAPER, cursor="hand2", font=("Segoe UI", 10))
        close.pack(side="right")
        close.bind("<Button-1>", lambda _: self.hide())
        home = tk.Label(top, text=" Send Moose home ", bg=INK, fg=ANTLER, cursor="hand2", font=("Segoe UI", 9))
        home.pack(side="right")
        home.bind("<Button-1>", lambda _: self.pet.root.destroy())
        home.bind("<Enter>", lambda _: home.configure(fg=PAPER))
        home.bind("<Leave>", lambda _: home.configure(fg=ANTLER))

        self.build_input(window)

        body = tk.Frame(window, bg=PAPER)
        body.pack(fill="both", expand=True)
        scroll = tk.Scrollbar(body)
        scroll.pack(side="right", fill="y")
        self.text = tk.Text(
            body, wrap="word", state="disabled", bg=PAPER, fg=INK, relief="flat", padx=8, pady=6,
            font=("Segoe UI", 10), yscrollcommand=scroll.set,
        )
        self.text.pack(side="left", fill="both", expand=True)
        scroll.config(command=self.text.yview)
        self.text.tag_config("you", font=("Segoe UI", 10, "bold"))
        self.text.tag_config("warning", foreground=WARNING, font=("Segoe UI", 10, "bold"))

        self.text.tag_config("info", foreground=HINT)
        self.text.tag_config("mono", font=("Consolas", 9))
        self.confirming = False

        self.add("Chat with me, or ask about hardware or software. /help lists the commands.\n")

    def build_input(self, window):
        size = lambda pixels: round(pixels * self.pet.dpi_scale)
        bar = tk.Frame(window, bg=PAPER)
        bar.pack(side="bottom", fill="x")
        self.status = tk.Label(bar, anchor="w", bg=PAPER, fg=HINT, font=("Segoe UI", 9, "italic"))

        self.box = tk.Frame(bar, bg=ANTLER, padx=size(2), pady=size(2))
        self.box.pack(fill="x", padx=size(10), pady=(size(4), size(10)))
        field = tk.Frame(self.box, bg=FIELD)
        field.pack(fill="x")

        send = tk.Label(field, text="➤", bg=BROWN, fg=PAPER, cursor="hand2", padx=size(10), font=("Segoe UI Symbol", 11))
        send.pack(side="right", fill="y")
        send.bind("<Button-1>", lambda _: self.send())
        send.bind("<Enter>", lambda _: send.configure(bg=DARK))
        send.bind("<Leave>", lambda _: send.configure(bg=BROWN))

        self.typed = tk.StringVar()
        self.entry = tk.Entry(
            field, textvariable=self.typed, bg=FIELD, fg=INK, relief="flat", borderwidth=0,
            highlightthickness=0, font=("Segoe UI", 10), insertbackground=INK, insertwidth=size(2),
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=size(8), ipady=size(6))

        hint = tk.Label(field, text="Ask Moose anything...", bg=FIELD, fg=HINT, cursor="xterm", font=("Segoe UI", 10))
        hint.bind("<Button-1>", lambda _: self.entry.focus_force())
        show_hint = lambda *_: hint.place_forget() if self.typed.get() else hint.place(in_=self.entry, x=0, rely=0.5, anchor="w")
        self.typed.trace_add("write", show_hint)
        show_hint()

        self.entry.bind("<Return>", lambda _: self.send())
        self.entry.bind("<Escape>", lambda _: self.hide())
        self.entry.bind("<FocusIn>", lambda _: self.box.configure(bg=BROWN))
        self.entry.bind("<FocusOut>", lambda _: self.box.configure(bg=ANTLER))

    def set_status(self, text):
        self.status.configure(text=text)
        if text:
            self.status.pack(before=self.box, fill="x", padx=round(10 * self.pet.dpi_scale))
        else:
            self.status.pack_forget()

    @property
    def showing(self):
        return self.window.state() == "normal"

    def add(self, text, tag=None):
        self.text.configure(state="normal")
        self.text.insert("end", text, tag or ())
        self.text.configure(state="disabled")
        self.text.see("end")

    def place(self):
        left, top, right, _ = work_area()
        width, height = round(BUBBLE_W * self.pet.dpi_scale), round(BUBBLE_H * self.pet.dpi_scale)
        x = min(max(self.pet.body.x + self.pet.width // 2 - width // 2, left), right - width)
        y = max(self.pet.body.y - height - 8, top)
        geometry = f"{width}x{height}+{x}+{y}"
        if self.window.geometry() != geometry:
            self.window.geometry(geometry)

    def show(self):
        self.place()
        self.window.deiconify()
        self.window.lift()
        self.take_focus()

    def take_focus(self):
        self.entry.focus_force()

    def hide(self):
        self.window.withdraw()

    def toggle(self):
        self.hide() if self.showing else self.show()

    def send(self):
        line = self.entry.get().strip()
        if not line or (self.busy and not self.confirming):
            return
        self.entry.delete(0, "end")
        self.add(f"\n{line}\n", "you")
        if self.confirming:
            self.confirming = False
            self.set_status("")
            self.pet.questions.put(line)
            return
        self.busy = True
        self.set_status("Working..." if line.startswith("/") else "Thinking...")
        self.answer_start = self.text.index("end-1c")
        self.pet.questions.put(line)

    def finish(self, note=""):
        self.busy = False
        self.set_status(note)
        self.clean_answer()

    def clean_answer(self):
        """Take out the ** bold marks the model writes, which a plain text box would show."""
        self.text.configure(state="normal")
        while self.answer_start:
            found = self.text.search("**", self.answer_start, "end")
            if not found:
                break
            self.text.delete(found, f"{found}+2c")
        self.text.configure(state="disabled")

    def handle(self, event):
        kind = event[0]
        if kind == "text":
            self.add(event[1])
        elif kind == "tool" and event[1] == "searching":
            self.set_status(f"Searching: {event[2]}")
        elif kind == "tool" and event[1] == "calculating":
            self.set_status(f"Calculating: {event[2]}")
        elif kind == "tool" and event[1] == "thinking":
            self.set_status("Thinking hard, this can take 5-10 minutes...")
        elif kind == "tool" and event[1] == "warning":
            self.add(f"\n{event[2].capitalize()}\n", "warning")
        elif kind == "tool":
            self.set_status("Saving what I learned...")
        elif kind == "info":
            self.add(f"{event[1]}\n", "info")
        elif kind == "panel":
            self.add(f"{event[1]}\n", "mono")
        elif kind == "status":
            self.set_status(event[1])
        elif kind == "confirm":
            self.confirming = True
            self.set_status(event[1])
            self.add(f"{event[1]}\n", "warning")
        elif kind == "finished":
            self.finish()
        elif kind == "quit":
            self.pet.root.destroy()
        elif kind == "done":
            self.add("\n")
            self.finish("Learned something new." if event[1] else "")
        else:
            self.add(f"{event[1]}\n", "warning")
            self.finish()


class Pet:
    def __init__(self):
        self.root = root = tk.Tk()
        root.report_callback_exception = self.log_error
        root.title("Moose")
        root.withdraw()
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-transparentcolor", TRANSPARENT)
        root.configure(bg=TRANSPARENT)

        self.dpi_scale = root.winfo_fpixels("1i") / 96
        self.scale = max(2, round(3 * self.dpi_scale))
        self.width = SPRITE_W * self.scale
        self.height = SPRITE_H * self.scale
        self.images = self.load_images()
        self.canvas = tk.Canvas(root, width=self.width, height=self.height, bg=TRANSPARENT, highlightthickness=0)
        self.canvas.pack()
        self.sprite = self.canvas.create_image(0, 0, anchor="nw", image=self.images["stand", 1])
        self.canvas.configure(cursor="hand2")
        never_take_focus(root)

        left, top, right, _ = work_area()
        self.body = Body(random.randint(left, right - self.width), top, self.scale)
        self.grab = None
        self.place()
        root.deiconify()

        self.questions, self.events = queue.Queue(), queue.Queue()
        threading.Thread(target=brain, args=(self.questions, self.events), daemon=True).start()
        self.chat = Chat(self)

        self.quip = small_window(root)
        self.quip_label = tk.Label(self.quip, bg=PAPER, fg=INK, font=("Segoe UI", 9, "bold"), padx=8, pady=4)
        self.quip_label.pack()
        self.quip_timer = None
        self.quip.configure(bg=INK, padx=2, pady=2)
        self.menu = self.build_menu()

        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<ButtonPress-3>", self.open_menu)
        self.tick()

    def log_error(self, *details):
        with open(moose.DATA_DIR / "pet_error.log", "a", encoding="utf-8") as log:
            log.write(time.strftime("%Y-%m-%d %H:%M:%S\n") + "".join(traceback.format_exception(*details)))

    def load_images(self):
        images = {}
        for name, grid in sprites().items():
            for facing in (1, -1):
                image = tk.PhotoImage(width=SPRITE_W, height=SPRITE_H)
                for y, row in enumerate(grid):
                    for x, colour in enumerate(row if facing == 1 else row[::-1]):
                        if colour:
                            image.put(colour, (x, y))
                images[name, facing] = image.zoom(self.scale)
        return images

    def build_menu(self):
        menu = small_window(self.root)
        menu.configure(bg=INK, padx=2, pady=2)
        for text, action in (("Talk to me", self.chat.show), ("Send Moose home", self.root.destroy)):
            item = tk.Label(menu, text=text, anchor="w", bg=PAPER, fg=INK, padx=10, pady=4, font=("Segoe UI", 9))
            item.pack(fill="x")
            item.bind("<Button-1>", lambda _, do=action: (menu.withdraw(), do()))
            item.bind("<Enter>", lambda _, label=item: label.configure(bg=ANTLER))
            item.bind("<Leave>", lambda _, label=item: label.configure(bg=PAPER))
        return menu

    def open_menu(self, event):
        self.root.after(0, self.show_menu, event.x_root, event.y_root)

    def show_menu(self, x, y):
        self.quip.withdraw()
        self.menu.update_idletasks()
        _, top, _, _ = work_area()
        self.menu.geometry(f"+{x}+{max(y - self.menu.winfo_reqheight(), top)}")
        self.menu.deiconify()
        self.root.after(MENU_MS, self.menu.withdraw)

    def press(self, event):
        self.grab = (event.x_root, event.y_root, self.body.x, self.body.y)
        self.dragging = False

    def drag(self, event):
        if not self.grab:
            return
        start_x, start_y, body_x, body_y = self.grab
        moved_x, moved_y = event.x_root - start_x, event.y_root - start_y
        if not self.dragging and max(abs(moved_x), abs(moved_y)) < DRAG_START:
            return
        self.dragging = True
        self.body.pick_up()
        self.body.move_to(body_x + moved_x, body_y + moved_y)

    def release(self, _):
        if self.grab and self.dragging:
            self.body.drop()
        elif self.grab:
            self.chat.toggle()
        self.grab = None

    def say(self, text):
        self.quip_label.configure(text=text)
        self.quip.update_idletasks()
        left, top, right, _ = work_area()
        width = self.quip.winfo_reqwidth()
        x = min(max(self.body.x + self.width // 2 - width // 2, left), right - width)
        y = max(self.body.y - self.quip.winfo_reqheight() - 4, top)
        self.quip.geometry(f"+{x}+{y}")
        self.quip.deiconify()
        if self.quip_timer:
            self.root.after_cancel(self.quip_timer)
        self.quip_timer = self.root.after(QUIP_MS, self.quip.withdraw)

    def place(self):
        self.root.geometry(f"{self.width}x{self.height}+{self.body.x}+{self.body.y}")

    def tick(self):
        self.root.after(TICK_MS, self.tick)
        while not self.events.empty():
            self.chat.handle(self.events.get())

        left, _, right, bottom = work_area()
        busy, chatting = self.chat.busy, self.chat.showing
        happened = self.body.step(left, right - self.width, bottom - self.height, seconds_idle(), busy, chatting)
        self.place()
        self.canvas.itemconfigure(self.sprite, image=self.images[self.body.pose(busy), self.body.facing])
        if chatting:
            self.chat.place()
        if happened == "landed":
            self.say(random.choice(LANDING))
        elif happened == "woke":
            self.say(random.choice(WAKING))


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except OSError:
        pass
    if already_running():
        return
    Pet().root.mainloop()


if __name__ == "__main__":
    sys.exit(main())
