"""/improve: Moose suggests a change to himself, and his owner decides.

1. The change is made in a throwaway copy of the project.
2. The tests run in that copy. If they fail, the change is thrown away.
3. The diff is shown, and only a typed "y" applies it.
4. Git records it, so /undo can take it back.

For now only persona.json can change, and it is data, not code. Web results and saved memory are
never given to the model here, so nothing Moose read online can steer a change to Moose.
"""
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.error import URLError

ROOT = Path(__file__).parent
IMPROVABLE_FILE = "persona.json"
COMMIT_PREFIX = "Moose improve:"
MAX_PERSONALITY_CHARS = 1500
MAX_FACTS = 20
MAX_FACT_CHARS = 300
MAX_WHEN_CHARS = 120
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f-\x9f]")
TEST_TIMEOUT = 120

PERSONA_SCHEMA = {
    "type": "object",
    "properties": {
        "personality": {"type": "array", "items": {"type": "string"}},
        "facts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"when": {"type": "string"}, "fact": {"type": "string"}},
                "required": ["when", "fact"],
            },
        },
    },
    "required": ["personality", "facts"],
}


def check_text(text, limit, label):
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"{label} must be text")
    if len(text) > limit:
        raise ValueError(f"{label} is too long")
    if CONTROL_CHARACTERS.search(text):
        raise ValueError(f"{label} has control characters")


def validate_persona(persona):
    """Raises ValueError unless this is a well-formed persona."""
    if not isinstance(persona, dict) or set(persona) != {"personality", "facts"}:
        raise ValueError("persona must have exactly personality and facts")
    lines = persona["personality"]
    if not isinstance(lines, list) or not lines:
        raise ValueError("personality must be a list of lines")
    for line in lines:
        check_text(line, MAX_PERSONALITY_CHARS, "a personality line")
    if sum(map(len, lines)) > MAX_PERSONALITY_CHARS:
        raise ValueError("personality is too long")
    facts = persona["facts"]
    if not isinstance(facts, list) or not facts or len(facts) > MAX_FACTS:
        raise ValueError(f"facts must be a list of 1 to {MAX_FACTS}")
    for fact in facts:
        if not isinstance(fact, dict) or set(fact) != {"when", "fact"}:
            raise ValueError("each fact must have exactly when and fact")
        check_text(fact["when"], MAX_WHEN_CHARS, "a fact's when")
        check_text(fact["fact"], MAX_FACT_CHARS, "a fact")
        try:
            re.compile(fact["when"])
        except re.error as error:
            raise ValueError(f"bad pattern {fact['when']!r}: {error}") from error


def git(root, *args):
    done = subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60
    )
    if done.returncode:
        raise OSError(done.stderr.strip() or f"git {args[0]} failed")
    return done.stdout


def copy_project(root, target):
    for name in git(root, "ls-files").splitlines():
        destination = Path(target) / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(root) / name, destination)


def run_tests(copy):
    """Run the tests and a start-up check inside the copy. Returns (passed, output)."""
    env = {key: value for key, value in os.environ.items() if key != "TAVILY_API_KEY"}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
        env["MOOSE_DATA"] = data
        commands = (
            ([sys.executable, "-m", "unittest", "discover", "-s", "tests"], None),
            ([sys.executable, "moose.py"], "/quit\n"),
        )
        for command, stdin in commands:
            done = subprocess.run(
                command, cwd=copy, env=env, input=stdin, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=TEST_TIMEOUT,
            )
            if done.returncode:
                return False, failure_summary(done.stdout + done.stderr)
    return True, ""


def failure_summary(output):
    """The names of the failed tests, without the tracebacks."""
    failed = [line.split(" (")[0] for line in output.splitlines() if line.startswith(("FAIL:", "ERROR:"))]
    return "\n".join(failed[:6]) or output[-300:]


def propose(request, current, ollama_json):
    prompt = (
        "You are editing your own settings file. Return the whole file as JSON, changing only "
        "what the request asks for.\n"
        "Keep every existing fact, and its when pattern, unless the request is about that fact.\n"
        "personality is a list of short lines. Each fact has when, a regular expression matched "
        "against the user's question, and fact, the text you are given when it matches.\n\n"
        f"Current file:\n{current}\n\nRequest: {request}"
    )
    return ollama_json(prompt, PERSONA_SCHEMA)


def persona_text(persona):
    return json.dumps(persona, indent=2, ensure_ascii=False) + "\n"


def improve(request, ui, ollama_json, root=ROOT, tests=run_tests):
    """Returns True if a change was applied."""
    try:
        if git(root, "status", "--porcelain"):
            ui.info("Commit your own changes first, so this stays easy to undo.")
            return False
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as copy:
            copy_project(root, copy)
            target = Path(copy) / IMPROVABLE_FILE
            current = target.read_text(encoding="utf-8")
            ui.working("Working on a change")
            try:
                persona = propose(request, current, ollama_json)
                validate_persona(persona)
                updated = persona_text(persona)
                target.write_text(updated, encoding="utf-8")
                ui.working("Testing the change")
                passed, output = tests(copy)
            finally:
                ui.done()
            if not passed:
                ui.info("The tests failed, so I threw that change away:\n" + output)
                return False
            changes = list(difflib.unified_diff(current.splitlines(), updated.splitlines(), lineterm="", n=1))[2:]
            if not changes:
                ui.info("That didn't change anything.")
                return False
            ui.diff(changes)
            if ui.confirm("Apply this change? (y/N)") != "y":
                ui.info("Thrown away. Nothing changed.")
                return False
            shutil.copy2(target, Path(root) / IMPROVABLE_FILE)
        git(root, "add", IMPROVABLE_FILE)
        git(root, "commit", "-m", f"{COMMIT_PREFIX} {' '.join(request.split())[:60]}")
        ui.info("Applied and saved in git. /undo takes it back.")
        return True
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired, URLError) as error:
        ui.info(f"Thrown away: {error}")
        return False


def undo(ui, root=ROOT):
    """Takes back the latest /improve change. Returns True if it did."""
    try:
        if git(root, "status", "--porcelain"):
            ui.info("Commit your own changes first, so this stays easy to undo.")
            return False
        if not git(root, "log", "-1", "--format=%s").startswith(COMMIT_PREFIX):
            ui.info("The latest change didn't come from /improve, so there's nothing to undo.")
            return False
        git(root, "revert", "--no-edit", "HEAD")
        ui.info("Undone.")
        return True
    except (OSError, subprocess.TimeoutExpired) as error:
        ui.info(f"Couldn't undo: {error}")
        return False
