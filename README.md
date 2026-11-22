# Ohmie

A local AI chatbot and assistant for hardware and software projects. You can chat with it about anything. It runs Inkling 2 Mini through llama.cpp, keeps notes, and looks things up online. It needs Python, Inkling (see below) and the small `pypdf` package, which `setup.bat` installs.

## Setup

1. Install [Python](https://python.org). Put Unsloth's llama.cpp build in `%USERPROFILE%\inkling-test\bin\llama` and `Inkling-2-Mini-UD-Q3_K_XL.gguf` (13.6 GB, from huggingface.co/unsloth/Inkling-2-Mini-GGUF) in `%USERPROFILE%\inkling-test\model`, or point `OHMIE_LLAMA_HOME` somewhere else.
2. Double-click `setup.bat` to install the PDF reader.
3. Double-click `ohmie.bat` to chat.
4. For proper web search, get a free key at [tavily.com](https://tavily.com) and type `/key tvly-yourkey` in Ohmie. Without one, Ohmie falls back to basic search.

You can also ask a single question: `ohmie.bat what is the ESP32-S3 flash size?`

## Using it

- `remember...` saves a note. Messages starting with remember, note, take a note, write down or don't forget all work.
- Ask a question and Ohmie checks its memory, then searches online if it needs to.
- Useful answers from the web are saved, so the next ask is faster.

| Command | What it does |
|---|---|
| `/notes` or `/notes word` | Show memory, or search it |
| `/forget <number>` | Delete one memory |
| `/think question` | Think hard before answering: takes several minutes, for tricky bugs where a careful answer matters more than speed |
| `/clear` | Start a new chat but keep memory. The chat otherwise carries on after closing Ohmie |
| `/key <your key>` | Save your Tavily search key |
| `/improve <change>` | Ask Ohmie to change his personality or facts |
| `/improve code <change>` | Ask Ohmie to change his own code |
| `/undo` | Take back the last `/improve` |
| `/quit` | Leave |

In the input box, the arrow keys, Home, End and Delete work. Up brings back earlier messages, Esc clears the box, and Ctrl+C clears it or, if it's empty, quits. `/help` closes on the next Enter.

Memory is in `data/memory.db`. Back that file up to keep what Ohmie knows.

## How it works

Python makes the decisions and the model only writes the text. Small models can claim to have saved or searched without doing it, so that part is left to code.

- **Notes** are saved by code, not by the model.
- **Searches** are triggered by code after a quick "does this need the web?" step.
- **Learning** means saving facts to memory and recalling them later. The model file itself never changes.
- **Personality and facts** are in `persona.json`. Facts are added only when a question calls for them, because small models tend to repeat anything in their system prompt. Safety rules are in `ohmie.py`, where `/improve` can't reach them.
- **Number check:** an answer containing numbers that aren't in the web results gets a warning and isn't saved.

The terminal look is in `ohmie_ui.py`, including the ohmie pixel art. When the output is piped, Ohmie prints plain text instead.

## How /improve works

`/improve make your jokes more dry` lets Ohmie suggest a change to himself, with you deciding.

1. **Separate copy:** he writes the change to a throwaway copy of the project.
2. **Tests:** the tests in `tests/` run in that copy. If they fail, the change is thrown away.
3. **Your approval:** you see exactly what changed, and only typing `y` applies it.
4. **Git:** approved changes are committed locally. `/undo` takes back the latest one. Pushing to GitHub stays up to you.

Describe the change in your own words. `<change>` is a placeholder, not something to type.

Only you can start it, because it only runs from a typed command. Saved memory is never given to the model during `/improve`.

Ohmie can search online first if the change needs it. Web pages can hide instructions, so the page text is marked as information only, and Ohmie names the page it used before you decide. That lowers the risk but doesn't remove it, so read any change that used the web especially carefully.

`/improve code add a /count command` changes real code, with two differences:

- **You approve first.** Tests would run the code the model wrote, so you see the diff before anything runs. Saying no means none of it ever ran.
- **One function at a time.** Only the functions listed in `EDITABLE` in `ohmie_improve.py` can change, plus new ones. Search, the number check, your key, the tests and `ohmie_improve.py` are out of reach.

Code changes need a restart. If one ever stops Ohmie from starting, run `git revert HEAD` in this folder.

The automatic checks catch mistakes, not a determined attacker. Read the diff before typing `y`. That is the real protection.

Run the tests yourself with `python -m unittest discover -s tests`.

## Known limits

- **Without a Tavily key, web search is weak.** DuckDuckGo blocks scripts and Bing often returns unrelated pages, so most lookups end up on Wikipedia.
- **PDF tables can come out jumbled,** because text extraction loses the table layout. Check voltages and pinouts against the datasheet page Ohmie cites.
- **Scanned PDFs can't be read,** because they contain images rather than text.
- **When a search fails,** Ohmie says so but may still answer from its own knowledge. Treat those answers as unverified.
- **The number check isn't complete.** It doesn't catch wrong words, or a real number used in the wrong place. Always confirm voltages and pinouts against the datasheet.
- **Saved facts can go stale.** Each one has a date. Use `/forget` to remove an old one.

## Changing the model

Ohmie starts Inkling's llama.cpp server itself (minimized, on port 8001) and stops it when you quit, because it uses about 15 GB of memory. If the server is already running, for example from `start-inkling.bat`, Ohmie uses it and leaves it running. To use another model, change `MODEL_FILE` and `SERVER_ARGS` at the top of `ohmie.py`.
