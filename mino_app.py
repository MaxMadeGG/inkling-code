"""Mino's chat window: an app with saved chats, a Think switch, PDF attachments and a Stop button.

The answers come from the same ask() as the terminal, so memory, search and the calculator work the same.
The window is pywebview (Windows' WebView2), so no browser opens. Run with pythonw to hide the console.
"""
import base64
import contextlib
import ctypes
import json
import logging
import re
import struct
import sys
import threading
import time
import traceback
import urllib.error
import webbrowser
from pathlib import Path

import mino
import mino_ui

APP_ID = "MaxMadeGG.Mino"
TITLE = "Mino"
PAGE = Path(__file__).parent / "app" / "index.html"
PDF_DIR = mino.DATA_DIR / "pdfs"
ICON_FILE = mino.DATA_DIR / "mino.ico"
LOG_FILE = mino.DATA_DIR / "app.log"
NEW_TITLE = "New chat"
TITLE_CHARS = 48
SUGGESTIONS = (
    "Which resistor for a red LED on 5 V?",
    "Why does my Arduino button read twice?",
    "Voltage divider to read a 12 V battery on an ESP32",
    "Explain I2C pull-up resistors",
)


def chat_title(text):
    title = re.sub(r"\s+", " ", text).strip()
    return title if len(title) <= TITLE_CHARS else title[: TITLE_CHARS - 1].rstrip() + "…"


def for_model(messages):
    """History for Inkling: drops questions that never got an answer (stopped or failed),
    so user and assistant turns keep alternating as the chat template expects."""
    history = []
    for message in messages:
        if message["role"] == "assistant" and history and history[-1]["role"] == "user":
            history.append(message)
        elif message["role"] == "user":
            if history and history[-1]["role"] == "user":
                history.pop()
            history.append(message)
    if history and history[-1]["role"] == "user":
        history.pop()
    return [{"role": m["role"], "content": m["content"]} for m in history[-mino.MAX_HISTORY :]]


class ChatStore:
    """The app's chats, in memory.db next to Mino's notes. The terminal's single chat is separate."""

    def __init__(self, db, pdf_dir=PDF_DIR):
        self.db = db
        self.pdf_dir = pdf_dir
        self.lock = threading.Lock()
        with self.lock, self.db:
            db.execute("CREATE TABLE IF NOT EXISTS app_chats (id INTEGER PRIMARY KEY, title TEXT, pdf TEXT, updated REAL)")
            db.execute("CREATE TABLE IF NOT EXISTS app_messages (chat INTEGER, role TEXT, content TEXT)")

    def chats(self):
        with self.lock:
            rows = self.db.execute("SELECT id, title, pdf FROM app_chats ORDER BY updated DESC").fetchall()
        return [{"id": i, "title": t, "pdf": p or ""} for i, t, p in rows]

    def get(self, chat):
        with self.lock:
            row = self.db.execute("SELECT id, title, pdf FROM app_chats WHERE id = ?", (chat,)).fetchone()
        return {"id": row[0], "title": row[1], "pdf": row[2] or ""} if row else None

    def create(self):
        with self.lock, self.db:
            return self.db.execute(
                "INSERT INTO app_chats (title, pdf, updated) VALUES (?, '', ?)", (NEW_TITLE, time.time())
            ).lastrowid

    def messages(self, chat):
        with self.lock:
            rows = self.db.execute("SELECT role, content FROM app_messages WHERE chat = ? ORDER BY rowid", (chat,))
            return [{"role": r, "content": c} for r, c in rows]

    def add(self, chat, role, content):
        with self.lock, self.db:
            self.db.execute("INSERT INTO app_messages VALUES (?, ?, ?)", (chat, role, content))
            self.db.execute("UPDATE app_chats SET updated = ? WHERE id = ?", (time.time(), chat))
            if role == "user":
                self.db.execute(
                    "UPDATE app_chats SET title = ? WHERE id = ? AND title = ?", (chat_title(content), chat, NEW_TITLE)
                )

    def delete(self, chat):
        with self.lock, self.db:
            self.db.execute("DELETE FROM app_messages WHERE chat = ?", (chat,))
            self.db.execute("DELETE FROM app_chats WHERE id = ?", (chat,))
        self.pdf_path(chat).unlink(missing_ok=True)

    def pdf_path(self, chat):
        return self.pdf_dir / f"{int(chat)}.pdf"

    def set_pdf(self, chat, name, data):
        if len(data) > mino.MAX_PDF_BYTES:
            raise ValueError("That PDF is over 40 MB.")
        if not data.startswith(b"%PDF"):
            raise ValueError("That file isn't a PDF.")
        self.pdf_dir.mkdir(parents=True, exist_ok=True)
        self.pdf_path(chat).write_bytes(data)
        with self.lock, self.db:
            self.db.execute("UPDATE app_chats SET pdf = ? WHERE id = ?", (Path(name).name, chat))

    def remove_pdf(self, chat):
        self.pdf_path(chat).unlink(missing_ok=True)
        with self.lock, self.db:
            self.db.execute("UPDATE app_chats SET pdf = '' WHERE id = ?", (chat,))


def make_icon(path, rows=mino_ui.MINO_BIG, palette=mino_ui.PALETTE, size=64):
    """Draw the copper Mino sprite into a .ico file (32-bit BMP inside, which every Windows reads)."""
    scale = size // max(len(rows[0]), len(rows))
    left = (size - len(rows[0]) * scale) // 2
    top = (size - len(rows) * scale) // 2
    pixels = bytearray(size * size * 4)
    for y in range(size):
        for x in range(size):
            row, column = (y - top) // scale, (x - left) // scale
            if 0 <= row < len(rows) and 0 <= column < len(rows[0]) and y >= top and x >= left:
                key = rows[row][column]
                if key in palette:
                    red, green, blue = palette[key]
                    flipped = size - 1 - y  # BMP rows go bottom-up.
                    pixels[(flipped * size + x) * 4 : (flipped * size + x) * 4 + 4] = bytes((blue, green, red, 255))
    mask = bytes(((size + 31) // 32) * 4 * size)
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, len(pixels) + len(mask), 0, 0, 0, 0)
    image = header + bytes(pixels) + mask
    entry = struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(image), 6 + 16)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<HHH", 0, 1, 1) + entry + image)


class ServerUI:
    """What start_server needs from a UI: a way to say what it's doing."""

    def __init__(self, app):
        self.app = app

    def info(self, text):
        self.app._set_status("loading", text)


class Api:
    """Everything the page can call. Names starting with _ stay hidden from JavaScript."""

    def __init__(self, memory, store):
        self._memory = memory
        self._store = store
        self._window = None
        self._server = None
        self._status = ("loading", "Starting…")
        self._busy = threading.Lock()
        self._stopping = False

    # Python -> page
    def _emit(self, kind, **data):
        if self._window:
            with contextlib.suppress(Exception):  # The window may be closing.
                self._window.evaluate_js(f"window.minoEvent({json.dumps({'kind': kind, **data})})")

    def _set_status(self, state, text):
        self._status = (state, text)
        self._emit("status", state=state, text=text)

    def _start_server(self):
        if not self._busy.acquire(blocking=False):
            return
        try:
            self._set_status("loading", "Starting Inkling…")
            self._server = mino.start_server(ServerUI(self))
            self._set_status("ready", "Inkling 2 Mini ready")
        except (OSError, RuntimeError) as error:
            self._set_status("error", str(error))
        finally:
            self._busy.release()

    # Page -> Python
    def state(self):
        state, text = self._status
        return {
            "chats": self._store.chats(),
            "status": state,
            "statusText": text,
            "sprite": mino_ui.MINO_BIG,
            "palette": {key: "#%02x%02x%02x" % rgb for key, rgb in mino_ui.PALETTE.items()},
            "words": mino_ui.THINKING_WORDS,
            "suggestions": SUGGESTIONS,
            "busy": self._busy.locked(),
        }

    def retry_server(self):
        threading.Thread(target=self._start_server, daemon=True).start()

    def open_chat(self, chat):
        info = self._store.get(chat)
        return {"chat": info, "messages": self._store.messages(chat) if info else []}

    def delete_chat(self, chat):
        self._store.delete(chat)
        return self._store.chats()

    def attach_pdf(self, chat):
        import webview

        paths = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("PDF files (*.pdf)",))
        if not paths:
            return None
        path = Path(paths[0] if isinstance(paths, (list, tuple)) else paths)
        return self._attach(chat, path.name, path.read_bytes())

    def attach_pdf_data(self, chat, name, data):
        return self._attach(chat, name, base64.b64decode(data.split(",", 1)[-1]))

    def _attach(self, chat, name, data):
        try:
            chat = chat or self._store.create()
            self._store.set_pdf(chat, name, data)
        except (OSError, ValueError) as error:
            return {"error": str(error)}
        return {"chat": chat, "name": Path(name).name, "chats": self._store.chats()}

    def remove_pdf(self, chat):
        self._store.remove_pdf(chat)
        return self._store.chats()

    def send(self, chat, text, think=False):
        text = text.strip()
        if not text:
            return {"error": "empty"}
        if self._status[0] != "ready":
            return {"error": "Inkling isn't ready yet."}
        if not self._busy.acquire(blocking=False):
            return {"error": "Mino is still answering."}
        try:
            chat = chat or self._store.create()
            history = for_model(self._store.messages(chat))
            self._store.add(chat, "user", text)
        except Exception:
            self._busy.release()
            raise
        threading.Thread(target=self._answer, args=(chat, history, text, bool(think)), daemon=True).start()
        return {"chat": chat, "chats": self._store.chats()}

    def stop(self):
        if self._busy.locked():
            self._stopping = True
            mino.cancel_requests()

    def open_link(self, url):
        if re.match(r"https?://", url or ""):
            webbrowser.open(url)

    def _answer(self, chat, history, text, think):
        streamed = []
        mino.allow_requests()
        self._stopping = False

        def on_text(chunk):
            streamed.append(chunk)
            self._emit("text", chat=chat, text=chunk)

        def on_tool(name, detail):
            self._emit("tool", chat=chat, name=name, detail=detail)

        outcome = {"chat": chat}
        try:
            document = ""
            pdf = self._store.get(chat)["pdf"]
            if pdf and self._store.pdf_path(chat).exists():
                on_tool("reading", pdf)
                try:
                    document = mino.read_pdf(self._store.pdf_path(chat).read_bytes(), text)
                except ValueError as error:
                    on_tool("warning", f"{pdf}: {error}")
            _, learned = mino.ask(self._memory, history, text, on_text, on_tool, think=think, document=document)
            outcome["learned"] = learned
        except Exception as error:
            if self._stopping:
                outcome["stopped"] = True
            elif isinstance(error, urllib.error.HTTPError):
                outcome["error"] = f"Inkling error {error.code}. Try again."
            elif isinstance(error, (urllib.error.URLError, ConnectionError)):
                outcome["error"] = "Can't reach Inkling."
                if not mino.server_ready():
                    self._set_status("error", "Inkling stopped. Press Retry to start it again.")
            else:
                logging.exception("answer failed")
                outcome["error"] = f"Something went wrong: {error}"
        finally:
            answer = "".join(streamed).strip()
            if answer:
                self._store.add(chat, "assistant", answer)
            self._busy.release()
            outcome["chats"] = self._store.chats()
            self._emit("done", **outcome)


def single_instance():
    """True if no other Mino window is open; otherwise brings that one to the front."""
    if sys.platform != "win32":
        return True
    kernel32 = ctypes.windll.kernel32
    single_instance.mutex = kernel32.CreateMutexW(None, False, "Local\\MinoAppWindow")
    if kernel32.GetLastError() != 183:  # ERROR_ALREADY_EXISTS
        return True
    user32 = ctypes.windll.user32
    window = user32.FindWindowW(None, TITLE)
    if window:
        user32.ShowWindow(window, 9)  # SW_RESTORE
        user32.SetForegroundWindow(window)
    return False


def style_window(window):
    """Copper icon in the title bar and taskbar, and a dark title bar to match the page."""
    if sys.platform != "win32":
        return
    with contextlib.suppress(Exception):
        hwnd = int(window.native.Handle.ToInt64())
        user32 = ctypes.windll.user32
        user32.LoadImageW.restype = ctypes.c_void_p
        user32.SendMessageW.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p)
        for which, size in ((0, 16), (1, 32)):
            icon = user32.LoadImageW(None, str(ICON_FILE), 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
            if icon:
                user32.SendMessageW(hwnd, 0x80, which, icon)  # WM_SETICON
        dark = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))


def main():
    mino.DATA_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=LOG_FILE, level=logging.WARNING, format="%(asctime)s %(message)s")
    sys.excepthook = lambda *error: logging.error("".join(traceback.format_exception(*error)))
    if not single_instance():
        return
    import webview

    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    if not ICON_FILE.exists():
        make_icon(ICON_FILE)
    memory = mino.Memory(mino.DATA_DIR / "memory.db", any_thread=True)
    api = Api(memory, ChatStore(memory.db))
    window = webview.create_window(
        TITLE, url=str(PAGE), js_api=api, width=1100, height=760, min_size=(720, 520), background_color="#1c1b1a"
    )
    api._window = window
    window.events.shown += lambda: style_window(window)
    try:
        webview.start(api.retry_server)
    finally:
        mino.cancel_requests()
        mino.stop_server(api._server)


if __name__ == "__main__":
    main()
