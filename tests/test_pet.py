"""Tests for the desktop moose. No windows open here, so they can't take focus."""
import json
import queue
import random
import sys
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))

import moose_pet
from moose_pet import SLEEP_AFTER, Body


def on_floor(rng=None):
    body = Body(100, 500, 3, rng or random.Random(1))
    body.y = 500
    body.state = "stand"
    body.timer = 1
    return body


class Sprites(unittest.TestCase):
    def test_every_pose_is_full_size(self):
        for name, grid in moose_pet.sprites().items():
            self.assertEqual(len(grid), moose_pet.SPRITE_H, name)
            self.assertTrue(all(len(row) == moose_pet.SPRITE_W for row in grid), name)

    def test_every_pose_the_body_can_ask_for_exists(self):
        names = set(moose_pet.sprites())
        body = on_floor()
        for state in ("stand", "walk", "held", "fall", "land", "sleep"):
            body.state = state
            for busy in (False, True):
                for body.ticks in range(100):
                    self.assertIn(body.pose(busy), names)

    def test_no_pose_uses_the_see_through_colour(self):
        for grid in moose_pet.sprites().values():
            self.assertNotIn(moose_pet.TRANSPARENT, {colour for row in grid for colour in row})


class Movement(unittest.TestCase):
    def test_stays_on_screen_and_on_the_floor(self):
        body = on_floor()
        for _ in range(20000):
            body.step(0, 800, 500, 30)
            self.assertTrue(0 <= body.x <= 800)
            self.assertEqual(body.y, 500)

    def test_actually_walks(self):
        body = on_floor()
        seen = set()
        for _ in range(3000):
            body.step(0, 800, 500, 30)
            seen.add(body.x)
        self.assertGreater(len(seen), 50)

    def test_stays_put_while_chatting_or_thinking(self):
        for flags in ({"chatting": True}, {"busy": True}):
            body = on_floor()
            for _ in range(500):
                body.step(0, 800, 500, 30, **flags)
            self.assertEqual(body.x, 100)

    def test_shrinking_screen_brings_it_back(self):
        body = on_floor()
        body.x = 5000
        body.step(0, 800, 400, 30)
        self.assertEqual((body.x, body.y), (800, 400))


class Dragging(unittest.TestCase):
    def test_held_moose_ignores_gravity(self):
        body = on_floor()
        body.pick_up()
        body.move_to(300, 50)
        for _ in range(50):
            body.step(0, 800, 500, 30)
        self.assertEqual((body.x, body.y), (300, 50))

    def test_dropped_moose_falls_and_lands_once(self):
        body = on_floor()
        body.pick_up()
        body.move_to(300, 50)
        body.drop()
        events = [body.step(0, 800, 500, 30) for _ in range(100)]
        self.assertEqual(events.count("landed"), 1)
        self.assertEqual(body.y, 500)

    def test_dropped_off_screen_comes_back(self):
        body = on_floor()
        body.pick_up()
        body.move_to(5000, 50)
        body.drop()
        for _ in range(100):
            body.step(0, 800, 500, 30)
        self.assertTrue(0 <= body.x <= 800)


class Sleeping(unittest.TestCase):
    def test_sleeps_when_you_are_away_and_wakes_when_you_return(self):
        body = on_floor()
        body.step(0, 800, 500, SLEEP_AFTER + 1)
        body.step(0, 800, 500, SLEEP_AFTER + 1)
        self.assertEqual(body.state, "sleep")
        self.assertEqual(body.step(0, 800, 500, SLEEP_AFTER + 2), "")
        self.assertEqual(body.step(0, 800, 500, 0), "woke")

    def test_stays_awake_for_chat_and_answers(self):
        for flags in ({"chatting": True}, {"busy": True}):
            body = on_floor()
            for _ in range(50):
                body.step(0, 800, 500, SLEEP_AFTER + 1, **flags)
            self.assertNotEqual(body.state, "sleep")

    def test_an_answer_wakes_it(self):
        body = on_floor()
        body.state = "sleep"
        self.assertEqual(body.step(0, 800, 500, SLEEP_AFTER + 1, busy=True), "woke")


class Brain(unittest.TestCase):
    """The pet has to use moose.ask, or it stops being the same expert."""

    def run_brain(self, ask):
        questions, events = queue.Queue(), queue.Queue()
        with mock.patch("moose.Memory"), mock.patch("moose.ask", ask):
            threading.Thread(target=moose_pet.brain, args=(questions, events), daemon=True).start()
            questions.put("what is the max current of an ESP32 pin?")
            first = events.get(timeout=5)
        return ask, first

    def test_questions_go_through_moose_ask(self):
        ask, first = self.run_brain(mock.Mock(return_value=("answer", 1)))
        self.assertEqual(ask.call_args.args[2], "what is the max current of an ESP32 pin?")
        self.assertEqual(first, ("done", 1))

    def test_no_ollama_is_explained(self):
        _, first = self.run_brain(mock.Mock(side_effect=urllib.error.URLError("refused")))
        self.assertEqual(first[0], "error")
        self.assertIn("Ollama", first[1])

    def test_unexpected_errors_do_not_kill_the_thread(self):
        _, first = self.run_brain(mock.Mock(side_effect=KeyError("message")))
        self.assertEqual(first[0], "error")


class Commands(unittest.TestCase):
    """Slash commands typed in the bubble run the terminal's own command code."""

    def start(self):
        questions, events = queue.Queue(), queue.Queue()
        threading.Thread(target=moose_pet.brain, args=(questions, events), daemon=True).start()
        return questions, events

    def until(self, events, kind):
        seen = []
        while not seen or seen[-1][0] != kind:
            seen.append(events.get(timeout=5))
        return seen

    def test_help_lists_the_commands(self):
        with mock.patch("moose.Memory"), mock.patch("moose.ask") as ask:
            questions, events = self.start()
            questions.put("/help")
            seen = self.until(events, "finished")
        ask.assert_not_called()
        self.assertIn("/improve", " ".join(str(event) for event in seen))

    def test_quit_closes_the_pet(self):
        with mock.patch("moose.Memory"):
            questions, events = self.start()
            questions.put("/quit")
            self.assertEqual(events.get(timeout=5), ("quit",))

    def test_confirm_waits_for_the_next_typed_line(self):
        def improve(request, ui, *args, **kwargs):
            ui.info("yes" if ui.confirm("Apply this change? (y/N)") == "y" else "no")

        with mock.patch("moose.Memory"), mock.patch("moose_improve.improve", improve), \
                mock.patch("moose.improve_research", return_value=("", "")):
            questions, events = self.start()
            questions.put("/improve be more playful please")
            self.until(events, "confirm")
            questions.put("Y")
            seen = self.until(events, "finished")
        self.assertIn(("info", "yes"), seen)


class Expertise(unittest.TestCase):
    def test_persona_claims_hardware_and_software(self):
        persona = json.loads((Path(__file__).parent.parent / "persona.json").read_text(encoding="utf-8"))
        text = " ".join(persona["personality"]).lower()
        self.assertIn("hardware", text)
        self.assertIn("software", text)


if __name__ == "__main__":
    unittest.main()
