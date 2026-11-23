"""The chat window's logic, without opening a window or loading the model."""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MINO_DATA", tempfile.mkdtemp())

import mino
import mino_app


class Store(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.store = mino_app.ChatStore(db, self.folder / "pdfs")

    def test_title_comes_from_the_first_question(self):
        chat = self.store.create()
        self.assertEqual(self.store.get(chat)["title"], "New chat")
        self.store.add(chat, "user", "Why does my\nbutton read twice?")
        self.store.add(chat, "assistant", "Bounce.")
        self.store.add(chat, "user", "And how do I fix it?")
        self.assertEqual(self.store.get(chat)["title"], "Why does my button read twice?")
        self.assertEqual([m["role"] for m in self.store.messages(chat)], ["user", "assistant", "user"])

    def test_long_titles_are_cut(self):
        chat = self.store.create()
        self.store.add(chat, "user", "word " * 40)
        self.assertLessEqual(len(self.store.get(chat)["title"]), mino_app.TITLE_CHARS)

    def test_newest_chat_first(self):
        first, second = self.store.create(), self.store.create()
        self.store.add(first, "user", "later")
        self.assertEqual([c["id"] for c in self.store.chats()], [first, second])

    def test_pdf_attach_and_delete(self):
        chat = self.store.create()
        self.store.set_pdf(chat, r"C:\stuff\esp32.pdf", b"%PDF-1.4 hello")
        self.assertEqual(self.store.get(chat)["pdf"], "esp32.pdf")
        self.assertTrue(self.store.pdf_path(chat).exists())
        with self.assertRaises(ValueError):
            self.store.set_pdf(chat, "notes.pdf", b"not a pdf")
        self.store.delete(chat)
        self.assertFalse(self.store.pdf_path(chat).exists())
        self.assertIsNone(self.store.get(chat))


class History(unittest.TestCase):
    def test_unanswered_questions_are_left_out(self):
        messages = [
            {"role": "user", "content": "a"},
            {"role": "assistant", "content": "A"},
            {"role": "user", "content": "stopped"},
            {"role": "user", "content": "b"},
            {"role": "assistant", "content": "B"},
            {"role": "user", "content": "failed"},
        ]
        self.assertEqual([m["content"] for m in mino_app.for_model(messages)], ["a", "A", "b", "B"])

    def test_history_is_capped(self):
        messages = [{"role": r, "content": str(i)} for i in range(30) for r in ("user", "assistant")]
        self.assertEqual(len(mino_app.for_model(messages)), mino.MAX_HISTORY)


class Icon(unittest.TestCase):
    def test_icon_file_is_valid(self):
        path = Path(tempfile.mkdtemp()) / "mino.ico"
        mino_app.make_icon(path)
        data = path.read_bytes()
        self.assertEqual(data[:6], b"\x00\x00\x01\x00\x01\x00")
        self.assertEqual(len(data), 6 + 16 + 40 + 64 * 64 * 4 + 8 * 64)


class Document(unittest.TestCase):
    def test_pdf_pages_reach_the_prompt(self):
        prompt = mino.build_prompt("max current?", [], "", "", document="[PDF page 4]\n40 mA")
        self.assertIn("PDF the user attached", prompt)
        self.assertIn("40 mA", prompt)
        self.assertNotIn("PDF the user attached", mino.build_prompt("max current?", [], "", ""))


class SlowServer(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/apply-template":
            data = b'{"prompt": "hi"}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        try:
            for _ in range(100):
                chunk = {"content": "x"}
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                self.wfile.flush()
                time.sleep(0.1)
        except OSError:
            pass

    def log_message(self, *args):
        pass


class Stop(unittest.TestCase):
    def test_stop_cuts_a_running_answer(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), SlowServer)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        old_url = mino.SERVER_URL
        mino.SERVER_URL = f"http://127.0.0.1:{server.server_port}"
        result = {}

        def run():
            try:
                result["text"] = mino.model_chat([{"role": "user", "content": "hi"}])
            except Exception as error:
                result["error"] = error

        try:
            mino.allow_requests()
            worker = threading.Thread(target=run)
            started = time.time()
            worker.start()
            time.sleep(0.5)
            mino.cancel_requests()
            worker.join(5)
            self.assertFalse(worker.is_alive())
            self.assertLess(time.time() - started, 3)  # The full answer would take 10 s.
            with self.assertRaises(mino.Cancelled):  # And nothing new starts until allowed again.
                mino.model_chat([{"role": "user", "content": "hi"}])
        finally:
            mino.allow_requests()
            mino.SERVER_URL = old_url
            server.shutdown()


if __name__ == "__main__":
    unittest.main()
