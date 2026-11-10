# Moose handover notes

Where the project stands and why it works this way. Start here in a new session. `README.md` covers how to use it.

## Current state

- Runs on `llama3.1:latest` through Ollama. Opened by typing `Moose` in a terminal, or with Ctrl+Alt+M. That key belongs to `Moose.lnk` in the Start Menu Programs folder, which points at `moose.bat`. It isn't the Startup shortcut, which opens the desktop moose.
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

## Model upgrade (in progress, 2026-11-10)

Made asked for Moose to be better at code and smarter. Nothing in the code has changed yet; `MODEL` is still `moose` (Llama 3.1, built from `Modelfile`).

- Hardware: Ryzen 7 7840S, Radeon 780M iGPU, 28 GB RAM. Ollama already runs fully on the GPU through Vulkan (`OLLAMA_VULKAN=1`). Every 8B model runs at about 9 tokens/s, limited by memory speed, so speed won't improve by switching between dense 8B models.
- Downloaded: `qwen3:8b` and `gpt-oss:20b` (13 GB). Download speed here is about 4-5 MB/s.
- Qwen3 8B vs Llama 3.1, same questions: Qwen got the 3D-print speed maths right (2 h 40 at 160% = 100 min; Llama said 256), and both got the LED resistor and `=` vs `==` bug. Qwen with `think: false` cut `is_prime` short once. With `think: true` it was right but took 2-4 minutes per answer, which is too slow for chat. Neither noticed that `digitalRead(2)=HIGH` doesn't compile.
- gpt-oss 20B (mixture of experts, about 3.6B active, so it should be about as fast as an 8B) is the strongest candidate but untested: the benchmark was killed for low system memory while it loaded, with other apps open. Retry with apps closed. Use `think: "low"` or `"medium"`, since gpt-oss takes effort levels, not true/false.
- Qwen3 30B-A3B (`qwen3:30b-a3b-instruct-2507-q4_K_M`, about 19 GB) was dropped: too slow to download, and likely too big for 28 GB with other apps open. Any leftover `-partial` blob in `~/.ollama/models/blobs` can be deleted.
- The benchmark script was in a temporary folder and is gone. It sent 5 questions straight to `/api/chat` (temperature 0.3, num_ctx 8192): `is_prime`, the `=` bug, the 160% print time, a 12 V divider with 10k/4.7k (3.84 V, not safe for 3.3 V), and a debounced toggle sketch with millis().
- Next: if gpt-oss fits in memory, compare it, then switch via `Modelfile` (`FROM` line, rebuild `moose`). Otherwise use Qwen3 8B. A thinking model needs `think` set in `ollama_request` so reasoning doesn't land in the answer. Then update the `model` fact in `persona.json`, the README, and rerun `tests/`. The desktop moose keeps the model loaded, so a 13 GB model there costs RAM all day.
