# Moose handover notes

Where the project stands and why it works this way. Start here in a new session. `README.md` covers how to use it.

## Current state

- Runs on `qwen3:8b` through Ollama (switched from Llama 3.1 on 2026-11-14). `ollama_request` sends `"think": False`, because Qwen3 otherwise thinks for minutes before answering. Opened by typing `Moose` in a terminal, or with Ctrl+Alt+M. That key belongs to `Moose.lnk` in the Start Menu Programs folder, which points at `moose.bat`. It isn't the Startup shortcut, which opens the desktop moose.
- Python does all arithmetic through a built-in calculator (see Decisions).
- Keep the name Moose, not Llama: the model underneath has changed before. Llama's license only requires a name starting with "Llama" for a fine-tuned model that is distributed, and none is.
- Created by Made (written just like that, not MADE). YouTube: @Made-itsMade, hardware and electronics projects.
- The name stands for Made Operational Open-Source Self-Experimenting.
- Moose doesn't mention Claude Code. That was removed on request, and a test enforces it.

## Files

| File | Purpose |
|---|---|
| `moose.py` | Chat, memory, search, PDF reading, commands, safety rules |
| `moose_ui.py` | Terminal look, input box, key reading |
| `moose_improve.py` | `/improve` and `/undo` |
| `moose_pet.py` | The desktop moose, opened with `moosepet` |
| `persona.json` | Personality and facts, which `/improve` can edit |
| `tests/test_moose.py` | Decides whether a change survives |

## Decisions and why

- **Llama over Mistral:** Mistral 7B talked poorly and was slower in a same-questions comparison, so it was removed.
- **Python controls saving and searching:** the models claimed to do those things without doing them, and invented versions.
- **Facts are added only when asked about:** the model repeats anything in its system prompt.
- **Safety rules live in `RULES` in `moose.py`:** `/improve` can't reach them.
- **`/improve code` shows the diff before tests run:** tests execute the model's code, so nothing runs without a typed `y`.
- **Code changes are one function at a time, from `EDITABLE`:** whole files are too big for the model.
- **The model writes code in plain code blocks:** JSON mode returned nothing.
- **`/improve` may search the web:** Made chose this and accepted the risk. Saved memory stays out of it.
- **Key reading uses console events:** `msvcrt` can't tell arrow keys from a typed à.
- **Tavily for search:** free with no card when chosen. DuckDuckGo blocks scripts and shouldn't be bypassed, and Bing returned unrelated pages.
- **The desktop moose calls `moose.ask`:** it has to stay the same hardware and software expert, so it never gets its own prompt or rules. Its jokes are fixed lines in Python, and chat answers aren't made funnier.
- **The desktop moose runs commands through `moose.handle_command`:** a `PetUI` in `moose_pet.py` turns the terminal's output into chat-bubble events, and `confirm` waits for the next typed line, so `/improve` keeps its typed-`y` approval.
- **Python does the arithmetic:** `plan_message` (the same call that decides on searching) has the model write each calculation as working plus a Python expression. `calculate` works it out by walking the AST (numbers, operators, `math` functions only, with size caps), so nothing is ever run as code. Results go into the prompt and show as `Calculate(...)` lines. Fine-tuning wasn't an option: there's no NVIDIA GPU here.
- **The desktop moose uses `tkinter`:** that keeps Moose free of new packages. Pixel art suits it because window transparency gives hard edges.

## Lessons from testing

- Try `/improve` with the real model and approval forced on. Trials found it replacing the chat function with `pass`, making unrelated edits and inventing methods, while the tests passed.
- A hostile fake web page made the model try to read the key. Only the code checks stopped it, so don't weaken them.
- Unit tests passed while real arrow keys were broken. Check terminal changes with screenshots of a real console, in a window that doesn't take focus.
- Tk only creates the real window the first time it's shown, so setting no-activate earlier silently does nothing. That let the pet steal focus for about 3.6 seconds. `never_take_focus` shows each window once, invisibly and off screen, first.
- Check pet focus from a separate process that watches the foreground window. A check inside the pet can't be trusted, and synthetic mouse events can collide with real mouse movement.
- Keep non-ASCII out of PowerShell test scripts. PowerShell 5.1 misreads them, which caused a false corruption bug.
- Commits starting `Moose improve:` were approved by Made, so ask before reverting them.
- There is no `gh` CLI on this PC. Use plain git.
- Calculator trial (2026-11-04, real model): it fixes arithmetic, where Llama alone got 4837 x 279, 17.5% of 3460, 8734 / 37 and an LED resistor wrong. Choosing the formula is still Llama's job and it often fails: it skips the sum, writes a wrong one (`14 * 60 + 25 * 1.3` for a print at 130% speed), or leaves out pi. Prompt tuning on one set of questions didn't carry over to new ones, so test with fresh questions.

## Open items

- Tavily has never been tested live, because no key has been added yet. Add one with `/key`, then try a real datasheet search.
- Windows Terminal and very narrow windows are untested.
- The desktop moose stays on the main screen, shows over fullscreen apps and games, and can only be dropped, not thrown. Next ideas: tripping, Llama-written comments, and window-title jokes (title only, never the screen).
- A real clipboard paste and the Ollama error message haven't been checked in a real console.
- `command_improve_code` in `moose.py` is an unused function from an approved change. It's harmless.
- `/count`, if added by the model, tends to use `memory.recent()`, which stops at 50.
- Llama 3.1 is the limit on `/improve code`, on accuracy and on picking maths formulas. A smarter model is the next big improvement. Model comparison started 2026-11-10 but isn't finished (see below).

## Model upgrade (done 2026-11-14)

Made chose Qwen3 8B over gpt-oss:20b because it's smaller and the laptop needed disk space; gpt-oss was deleted untested. DeepSeek was discussed and skipped: the full models are far too big, and the small R1 distills are Qwen/Llama models that always think (too slow for chat).

- Earlier comparison: Qwen3 got the 160% print-time maths right where Llama said 256 min; with thinking off it once cut `is_prime` short. Live check after the switch: model fact and print maths right, 2-8 s per answer, no `<think>` text leaking.
- `llama3.1:latest` (4.9 GB) is still downloaded as a fallback: change `FROM` in `Modelfile` back and rerun `ollama create moose -f Modelfile`. Delete it with `ollama rm llama3.1` once Qwen has proven itself.
- Restart the desktop moose to pick up the new model.
