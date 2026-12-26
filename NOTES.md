# Inkling Code handover notes (the project was called Mino)

Where the project stands and why it works this way. Start here in a new session. `README.md` covers how to use it.

## Current state

- **Runs on Inkling 2 Mini (since 2026-11-22)** through Unsloth's llama.cpp build (b12776-mix Vulkan since 2026-11-28, was b12588-mix), not Ollama: Ollama can't load Inkling, and it was uninstalled on 2026-11-28. `start_server` in `inkling_chat.py` starts `llama-server` minimized from `%USERPROFILE%\inkling-test` (`MINO_LLAMA_HOME`), waits for `/health`, and `stop_server` closes it on exit to free about 15 GB; an already-running server is used and left alone. Requests use the OpenAI-style `/v1/chat/completions` (`model_request`, `model_chat` streaming, `model_json` with `response_format` json_schema). The desktop pet was removed the same day as not useful; Qwen3 8B was deleted.

- Inkling can't fully stop thinking: `reasoning_effort: none` (template kwarg) only keeps it short, so answers take about 30 s to 3 min at about 6-7 tokens/s on the 780M. `/think` sets it to `high`. `-c 16384` crashed with Vulkan out of memory, so the context is 8192. Typing `Mino` in a terminal opens the terminal version.
- Python does all arithmetic through a built-in calculator (see Decisions).
- Keep the name Mino, not the model's name: the model underneath has changed before (Mistral, Llama 3.1, Qwen3, now Inkling 2 Mini).
- Created by Made (written just like that, not MADE). YouTube: @Made-itsMade, hardware and electronics projects.
- Files renamed 2026-12-25: mino.py -> inkling_chat.py, mino_ui.py -> inkling_chat_ui.py, mino_improve.py -> inkling_improve.py, mino.bat -> inkling-chat.bat, test_mino.py -> test_inkling_chat.py. The old chat now opens with `inkling-chat`; it still calls itself Mino, and the MINO_* environment variables kept their names. Mentions of the new names in older notes were updated too.
- Folder renamed from `C:/Users/lucie/mino` to `C:/Users/lucie/inkling-code` on 2026-12-25, like the repo. User PATH, the PowerShell profile point there. The chat assistant in `inkling_chat.py` is still called Mino.
- Renamed to Mino on 2026-11-23 (Made's choice). Before that it was Ohmie (2026-11-22, from the ohm; repo MaxMadeGG/OhmieAI (later MinoAI, renamed inkling-code by the user on 2026-12-25), folder `C:/Users/lucie/ohmie`, Ctrl+Alt+O) and Moose (repo MaxMadeGG/MooseAI, folder `C:/Users/lucie/moose`). `/undo` still accepts `Moose improve:` and `Ohmie improve:` commits.
- **No logo (2026-11-28):** Made decided Mino has no logo or mascot. The copper sprite is gone from the terminal, the app and the window icon (Windows shows the default Python icon). Don't add one back.
- Mino doesn't mention Claude Code. That was removed on request, and a test enforces it.

## Speed (2026-11-23)

- Normal answers skip Inkling's thinking: `answer_prompt` renders the chat with `/apply-template` and adds `ANSWER_MARKER` (`<|message_model|><|content_text|>`), then `/completion` (streaming, or with `json_schema` for `model_json`). Inkling has no real off switch: effort "none" still thought 30 s to minutes. Measured on "resistor for a red LED on 5 V": planner 109 s -> 17 s, answer 61 s -> 29 s. Full asks now ~90-100 s (with a search), generation was ~4.6 tok/s then, 6.2-7.2 tok/s on the b12776-mix build (2026-11-28).
- Cost: without thinking the Arduino debounce code was broken (timer reset every loop). So `/think` and the app's Think switch use the old short think (effort "none" through `/v1/chat/completions`, 1-3 min), which got it right before; "high" (5-10 min) is no longer used.

## The chat app (2026-11-23)

- REMOVED 2026-12-25: the user only wants the terminal tools now. `mino_app.py`, `app/`, `tests/test_app.py` and the Start Menu shortcut (Ctrl+Alt+M) are gone, last in commit 38dfdb9. Its chats are still in `data/memory.db`. The rest of this section is history.
- `mino_app.py` + `app/index.html`: a pywebview window (WebView2, no browser UI), dark, Ollama-like. Made asked for "like an app, no browser". pywebview 6.2.1 + pythonnet 3.2.1 work on Python 3.14.
- Answers go through the same `inkling_chat.ask`, so memory, search, calculator and learning behave as in the terminal. Slash commands are terminal-only.
- Chats live in `app_chats` / `app_messages` in `memory.db` (the terminal's single `chat` table is separate). Titles come from the first question. `for_model` drops questions that never got an answer so the roles keep alternating.
- PDF per chat: stored in `data/pdfs/<chat>.pdf`; each question runs `read_pdf` on it and passes the pages to `ask(document=...)`. Not learned from.
- Stop: `inkling_chat.cancel_requests()` blocks new Inkling requests and shuts down the sockets of running ones (closing alone doesn't wake a blocked read on Windows); llama-server drops the work when the connection goes. `allow_requests()` before each answer. Partial answers are saved.
- The app starts Inkling on open (status dot in the sidebar, Retry on failure) and stops it on close, unless it was already running. One window only (named mutex; a second launch brings the first to the front).
- Errors go to `data/app.log` (pythonw has no console).
- Tested with a fake llama-server (streaming + planner JSON) and screenshots via PrintWindow with the window created `focus=False`; not yet tried with the real model.

## Inkling Code (2026-12-24)

- `inkling_code.py` + `inkling-code.bat`: a small terminal coding agent on Inkling (imports `inkling_chat` for the server start/stop, `post_json` and `ANSWER_MARKER`, but has its own short system prompt). Ollama was asked about first; it can't load Inkling.
- Each step is one `/completion` call with a `json_schema`: an `anyOf` with one shape per tool (`additionalProperties: false`, fields in a fixed order). The first version had one flat schema with all fields optional, and Inkling put edit's old text in `text` every time, so edits never matched; the per-tool shapes fixed that.
- `edit` also matches loosely (ignores indentation and copied line numbers) when the exact text isn't found, and only if it matches one place.
- Context 8192: before each step the prompt is measured with `/tokenize`; the oldest tool results (beyond the newest 2) are cut to their first line, then the oldest turns are dropped. Reply limit 1400 tokens per step.
- New window: run from a terminal, it starts itself again in a new console (`INKLING_CODE_WINDOW=1`, CREATE_NEW_CONSOLE) and taskkills the shells it was typed into (cmd, or powershell -> cmd for the .bat), but only if the outermost one's parent is explorer / WindowsTerminal, so shells in VS Code or Claude Code are never killed. The Python launcher stub (python.exe -> python.exe) is skipped when walking parents. `--here` runs in the current terminal (use it for piped tests). Tested via a .bat opened through explorer: new window in the same folder with the args, old window closed.
- First real use from the home folder hung: `search` read every file under C:\Users\lucie whole (incl. the 14 GB model), and Ctrl+C was dead because CREATE_NEW_PROCESS_GROUP disables it in the new window. Now: no process group flag; files over 2 MB are skipped / refused; walks stop after 15 s or 20,000 files with a "give a smaller path" note; AppData is skipped; the prompt says search looks inside files and list+pattern finds names.
- 2026-12-24 later: Made wanted it to stay IN PowerShell, so running in place is the default again; the new-window mode is `--window`. A PowerShell profile (`Documents/WindowsPowerShell/Microsoft.PowerShell_profile.ps1`, made for this) defines `inkling` / `inkling-code` functions that call python directly, so there's no cmd.exe in between (no "Terminate batch job?" after Ctrl+C). The .bat files still work from cmd.
- Same spot: the launcher reads its console window's rect (GetConsoleWindow + GetWindowRect, SetProcessDPIAware) and passes it in `INKLING_CODE_RECT`; the new window MoveWindows itself there. Only when the old window is about to be closed. Tested: 300,200,900,500 -> same.
- Logo (2026-12-24, Made asked; Mino itself still has NO logo): `inkling_logo.py` = 65 frames of Inkling's animated logo (four ink blobs merging), 22 x 11 block characters, made from Made's screen recording (Downloads/Recording 2026-12-24 18.58.31.mp4, loop = 71 frames at 15 fps, crop 126,64 size 408). It plays while the server starts (start_server runs on a thread, its message goes to the status line) and stops on frame 0 with "Ready."; shown still if the server is already up.
- Look (2026-12-25, modelled on Claude Code): the typed task is redrawn as a grey bar (`ask_task`), thoughts are grey, each step is a bullet in plain words (`describe`) with its result under it (`under`, `summary`), diffs have line numbers and red/green backgrounds (`show_diff`), and the answer ends with time and steps. Only symbols Consolas can draw (● └ ─); fancier ones show as boxes. Bright colours because the user's PowerShell window is blue. The faint code (2m) isn't used, grey is 38;5;245.
- Typing while it works (2026-12-25): the Spinner thread also reads keys and draws a typing line under itself (`Typed`). Enter queues a message, which goes into the history before the next step; /commands run right away (see the next point); a half-typed draft just stays in the box at the next prompt. Before a yes/no question an unfinished draft must be sent or cleared, so typing can't answer it. Ctrl+C puts unsent messages back at the prompt. Keys are read with ReadConsoleInputW, because msvcrt.getwch ignores repeat counts and lost double letters. Tested in a real console with scripted replies, not yet with the real model; Ctrl+C with queued messages not tested.
- Commands while it works (2026-12-25): `Typed.show_sent` runs them on the spinner thread. `/clear`, `/cd` and `/exit` can't run beside a task (`ends_task`), so they set `TYPED.leave`, the main thread raises `Leave`, and the command runs from the queue after "Stopped.". `stream` and `run_command` check for that every 0.1-0.2 s, because shutting a socket down from another thread did NOT wake the blocked read on Windows. That also makes Ctrl+C work while Inkling is still reading the prompt, and a stopped or timed-out shell command is killed with everything it started. An `/undo` right before a yes/no question makes that edit fail with "the file changed". At the yes/no question itself only Enter / Esc / A work. Tested with a fake server and scripted keys (incl. Ctrl+C with queued messages), not yet with the real model.
- The place to type looks like Claude Code's: a thin grey line above and below, `>` and white text, and a footer (`type_box`). No filled background, the user hated that. `Typed` is its own small line editor (arrows, Home/End, Delete, up/down for earlier messages, Ctrl+Backspace, wraps inside the lines, at most 8 rows show), used at the prompt and under the spinner. `input()` was dropped there because its wrapped text ran into the bottom line; piped runs still use it.
- Not tested yet (2026-12-25): the real model with a message or command added mid-task, pasting, up arrow, Delete, resizing while typing.
- Testing the look without the model: replace `build_prompt`, `count_tokens` and `model_step` (return scripted JSON steps, with a `Spinner` and a short sleep) and run a `Session` in a new conhost window. Find it with FindWindow("ConsoleWindowClass", title), type with PostMessage WM_CHAR, screenshot with PrintWindow after SetProcessDPIAware.
- Web search (2026-12-25): `/search` toggles `Session.web`; `/search QUESTION` turns it on and queues the question. Only then does `schema()` contain the `web` tool, so Inkling can't use it while it's off (the system prompt tells it to ask for /search). `tool_web` uses the old chat's `web_search` / `read_page` (local addresses refused, Tavily if there's a key) and keeps 3500 characters of a page. /clear and /cd keep the setting; it's off at each start. The footer then says only "web search on" (the user wanted it short), plus the /yes notice if that's on. Page text is marked as information only, and having /yes and /search both on prints a warning (prompt injection).
- Fixes from the first real long task (2026-12-26, a Hack Club events app): (1) it sat on "Reading... 859 s" because a click had put the window in select mode (title "Select Windows PowerShell"), which pauses all output. `no_quick_edit()` now turns QuickEdit off while a task runs, so selecting/copying still works at the prompt. (2) It wanted to add code to a file but only had write (replaces all) and gave up; new `append` tool (path, content; makes the file if missing; diff + yes/no + /undo like write), and the prompt says to build long files as write + appends. Tested with a fake session, not yet with the real model.
- First real app (2026-12-26): a 230-line tkinter Hack Club events app (`C:\Users\lucie\hackclub-events`) took Inkling about 3 hours, and Made says it works. Slow parts: long code replies got cut at MAX_REPLY 1400 and had to be retried smaller, context hit 81%, and it had to fake appending with edit (old version, before append/note). Good next speed test: the same kind of app with append + note.
- Notes (2026-12-26, Made asked "a /note command so it takes notes"): a `note` tool (text, max 300 chars, no yes/no) plus `/note` (show), `/note TEXT` (add, marked "user"), `/note clear` (renamed to .old). Stored per folder in `data/code_notes/<folder>-<hash>.md`, NOT in the project, so team repos never get an Inkling file. The newest 1200 characters go into the system prompt every step, so they survive context cuts, /clear and restarts. The prompt tells Inkling to note plan / done / left on long tasks (the events app ran out of context at 81%). Tested with a fake session, not yet with the real model.
- Known, not fixed (2026-12-25): if python is killed instead of quitting with /exit (seen: a llama-server with no parent left over), the server keeps running with about 15 GB. The next start uses it but doesn't stop it, because it didn't start it.
- Spinner: a thread redraws `| / - \` with seconds and "reading" / "writing, N tokens" every 0.12 s, so it moves during prompt reading too.
- Tested 2026-12-24 on a buggy `average.py`: read, edit, run, done in 4 steps, about 3 minutes. With two Godot editors open (16.5 GB free) llama-server died with Vulkan ErrorOutOfDeviceMemory; it now prints a plain "close Godot/Fusion" message. `INKLING_CODE_LOG=<file>` keeps every raw step.

## Files

| File | Purpose |
|---|---|
| `inkling_chat.py` | Chat, memory, search, PDF reading, commands, safety rules |
| `inkling_chat_ui.py` | Terminal look, input box, key reading |
| `inkling_improve.py` | `/improve` and `/undo` |
| `persona.json` | Personality and facts, which `/improve` can edit |
| `tests/test_inkling_chat.py` | Decides whether a change survives |

## Decisions and why

- **Llama over Mistral:** Mistral 7B talked poorly and was slower in a same-questions comparison, so it was removed.
- **Python controls saving and searching:** the models claimed to do those things without doing them, and invented versions.
- **Facts are added only when asked about:** the model repeats anything in its system prompt.
- **Safety rules live in `RULES` in `inkling_chat.py`:** `/improve` can't reach them.
- **`/improve code` shows the diff before tests run:** tests execute the model's code, so nothing runs without a typed `y`.
- **Code changes are one function at a time, from `EDITABLE`:** whole files are too big for the model.
- **The model writes code in plain code blocks:** JSON mode returned nothing.
- **`/improve` may search the web:** Made chose this and accepted the risk. Saved memory stays out of it.
- **Key reading uses console events:** `msvcrt` can't tell arrow keys from a typed à.
- **Tavily for search:** free with no card when chosen. DuckDuckGo blocks scripts and shouldn't be bypassed, and Bing returned unrelated pages.
- **Python does the arithmetic:** `plan_message` (the same call that decides on searching) has the model write each calculation as working plus a Python expression. `calculate` works it out by walking the AST (numbers, operators, `math` functions only, with size caps), so nothing is ever run as code. Results go into the prompt and show as `Calculate(...)` lines. Fine-tuning wasn't an option: there's no NVIDIA GPU here.

## Lessons from testing

- Try `/improve` with the real model and approval forced on. Trials found it replacing the chat function with `pass`, making unrelated edits and inventing methods, while the tests passed.
- A hostile fake web page made the model try to read the key. Only the code checks stopped it, so don't weaken them.
- Unit tests passed while real arrow keys were broken. Check terminal changes with screenshots of a real console, in a window that doesn't take focus.
- Keep non-ASCII out of PowerShell test scripts. PowerShell 5.1 misreads them, which caused a false corruption bug.
- Commits starting `Mino improve:` were approved by Made, so ask before reverting them.
- There is no `gh` CLI on this PC. Use plain git.
- Calculator trial (2026-11-04, real model): it fixes arithmetic, where Llama alone got 4837 x 279, 17.5% of 3460, 8734 / 37 and an LED resistor wrong. Choosing the formula is still Llama's job and it often fails: it skips the sum, writes a wrong one (`14 * 60 + 25 * 1.3` for a print at 130% speed), or leaves out pi. Prompt tuning on one set of questions didn't carry over to new ones, so test with fresh questions.

## Open items

- Tavily has never been tested live, because no key has been added yet. Add one with `/key`, then try a real datasheet search.
- Windows Terminal and very narrow windows are untested.
- A real clipboard paste hasn't been checked in a real console.
- `command_improve_code` in `inkling_chat.py` is an unused function from an approved change. It's harmless.
- `/count`, if added by the model, tends to use `memory.recent()`, which stops at 50.
- Retest `/improve code` and the maths-formula trial on Qwen3; both were limited by Llama 3.1 before the switch.

## Saved chat (2026-11-14)

- The last `MAX_HISTORY` (12) messages are saved in the `chat` table of `memory.db`, so Mino keeps the conversation after closing. Each answer reloads it first (`answer` in `inkling_chat.py`); that was for the desktop moose, now removed, and is harmless. `/clear` empties it. Made asked for this after Mino wrote ESP32 code without knowing the board from earlier messages.
- Checked with the real model across a simulated restart: it remembered the ESP32, MicroPython and pin 34, and added `atten(ADC.ATTN_11DB)`.
- Plain numbers from the planning step (Qwen sometimes "calculates" `1 = 1`) are no longer shown as sums.

## Settings and /think (2026-11-14)

- `Modelfile` uses Qwen3's recommended non-thinking settings (temperature 0.7, top_p 0.8, top_k 20, min_p 0) instead of Llama's temperature 0.3. On the 5 benchmark questions answers were about the same as before, not better; kept because they're the maker's recommendation.
- `/think question` turns Qwen3's thinking on for one answer, with its thinking settings (`THINK_REQUEST` in `inkling_chat.py`). The thinking text arrives in a separate field, so it never shows. Benchmark: it fixed the `x = 5` question, where normal mode invented a missing semicolon or brace, but took 4-10 minutes per answer (is_prime 620 s, divider 536 s, Arduino sketch 473 s). The Arduino sketch was still buggy in every mode (normal mode toggles on press and release; thinking mode auto-repeats while held). So /think is for when waiting is fine, not a fix for code quality.
- Both modes now correctly say `if (digitalRead(2)=HIGH)` doesn't compile; Llama never did.
- Fine-tuning was ruled out again: no NVIDIA GPU, and amateur fine-tunes make a model worse at general questions.

## Model upgrade (done 2026-11-14)

Made chose Qwen3 8B over gpt-oss:20b because it's smaller and the laptop needed disk space; gpt-oss was deleted untested. DeepSeek was discussed and skipped: the full models are far too big, and the small R1 distills are Qwen/Llama models that always think (too slow for chat).

- Earlier comparison: Qwen3 got the 160% print-time maths right where Llama said 256 min; with thinking off it once cut `is_prime` short. Live check after the switch: model fact and print maths right, 2-8 s per answer, no `<think>` text leaking.
- Llama 3.1 was deleted on 2026-11-14 for disk space, so only `qwen3:8b` is installed (`mino` shares its files, so about 5 GB on disk in total). Everything runs locally; no cloud Qwen.

## Speed experiments (2026-11-28)

- llama-bench on the 780M (b12588-mix, Q3_K_XL): GPU reads ~56-60 tok/s and writes ~5.6-6.5 tok/s; CPU-only 41 / 5. The GPU barely helps because the graph has **194 splits** (some Inkling ops run on the CPU every layer). `-fa on` is now explicit in `SERVER_ARGS` (the server default "auto" probably already used it).
- Official llama.cpp (b12833) can't load our GGUF (`blk.24.attn_q.weight` missing): it needs the `Mainline_Support/` files from unsloth/Inkling-2-Mini-GGUF (re-download 13.6 GB) and has no DSpark drafter yet.
- DSpark speculative decoding (`-md dspark-...Q8_0_Old.gguf --spec-type draft-dspark --spec-draft-n-max 2`) on b12588-mix: **slower** (2.9 vs ~5 tok/s, 84/172 drafts accepted) and Vulkan out of memory on the 2nd question. Not used; files deleted. The new-format drafter needs a newer Unsloth build.
- **Switched to Unsloth b12776-mix (2026-11-27 build)**: llama-bench reads 60 -> 81 tok/s, writes 6.5 -> 7.8 tok/s; real Mino-style answers 5 -> 6.2-7.2 tok/s, same quality. It lives in `inkling-test/bin/llama` (what Mino and start-inkling.bat use); the old b12588 build is kept in `bin/llama-b12588-old` as a fallback. The new-format DSpark drafter (`dspark-Inkling-2-Mini-Q8_0.gguf`, 0.5 GB) should load in this build but was not retried.
