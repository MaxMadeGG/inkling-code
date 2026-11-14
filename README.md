# Moose

A local AI chatbot and assistant for hardware and software projects. You can chat with it about anything. It runs Qwen3 8B through Ollama, keeps notes, and looks things up online. It needs Ollama, Python and the small `pypdf` package, which `setup.bat` installs.

## Setup

1. Install [Ollama](https://ollama.com) and [Python](https://python.org).
2. Double-click `setup.bat`. It downloads about 5 GB.
3. Double-click `moose.bat` to chat.
4. For proper web search, get a free key at [tavily.com](https://tavily.com) and type `/key tvly-yourkey` in Moose. Without one, Moose falls back to basic search.

You can also ask a single question: `moose.bat what is the ESP32-S3 flash size?`

## Using it

- `remember...` saves a note. Messages starting with remember, note, take a note, write down or don't forget all work.
- Ask a question and Moose checks its memory, then searches online if it needs to.
- Useful answers from the web are saved, so the next ask is faster.

| Command | What it does |
|---|---|
| `/notes` or `/notes word` | Show memory, or search it |
| `/forget <number>` | Delete one memory |
| `/think question` | Think hard before answering: takes 5-10 minutes, for tricky bugs where a careful answer matters more than speed |
| `/clear` | Start a new chat but keep memory. The chat otherwise carries on after closing Moose, and the terminal and desktop moose share it |
| `/key <your key>` | Save your Tavily search key |
| `/improve <change>` | Ask Moose to change his personality or facts |
| `/improve code <change>` | Ask Moose to change his own code |
| `/undo` | Take back the last `/improve` |
| `/quit` | Leave |

In the input box, the arrow keys, Home, End and Delete work. Up brings back earlier messages, Esc clears the box, and Ctrl+C clears it or, if it's empty, quits. `/help` closes on the next Enter.

Memory is in `data/memory.db`. Back that file up to keep what Moose knows.

## Desktop moose

Type `moosepet` in a terminal, or double-click `moosepet.bat`, and a pixel moose drops onto your taskbar. It's the same Moose: same memory, web search, datasheet reading and safety rules.

- **Left-click** opens the chat bubble, and Esc or the X closes it.
- **Drag and let go** to drop it.
- **Send Moose home** closes the moose. It's at the top of the chat bubble and in the right-click menu, and `/quit` in the chat does the same.
- It falls asleep after 3 minutes without mouse or keyboard use, and wakes when you come back.

To start it automatically at login, put a shortcut to `moose_pet.py` run with `pythonw` in your Startup folder (press Win+R and type `shell:startup`). Delete the shortcut to stop that.

All the commands work in the chat bubble too, `/improve` included: type `y` in the box to approve a change. The moose never takes your keyboard focus unless you click it to chat. It stays on the main screen.

## How it works

Python makes the decisions and the model only writes the text. Small models can claim to have saved or searched without doing it, so that part is left to code.

- **Notes** are saved by code, not by the model.
- **Searches** are triggered by code after a quick "does this need the web?" step.
- **Learning** means saving facts to memory and recalling them later. The model file itself never changes.
- **Personality and facts** are in `persona.json`. Facts are added only when a question calls for them, because small models tend to repeat anything in their system prompt. Safety rules are in `moose.py`, where `/improve` can't reach them.
- **Number check:** an answer containing numbers that aren't in the web results gets a warning and isn't saved.

The terminal look is in `moose_ui.py`, including the moose pixel art. When the output is piped, Moose prints plain text instead.

## How /improve works

`/improve make your jokes more dry` lets Moose suggest a change to himself, with you deciding.

1. **Separate copy:** he writes the change to a throwaway copy of the project.
2. **Tests:** the tests in `tests/` run in that copy. If they fail, the change is thrown away.
3. **Your approval:** you see exactly what changed, and only typing `y` applies it.
4. **Git:** approved changes are committed locally. `/undo` takes back the latest one. Pushing to GitHub stays up to you.

Describe the change in your own words. `<change>` is a placeholder, not something to type.

Only you can start it, because it only runs from a typed command. Saved memory is never given to the model during `/improve`.

Moose can search online first if the change needs it. Web pages can hide instructions, so the page text is marked as information only, and Moose names the page it used before you decide. That lowers the risk but doesn't remove it, so read any change that used the web especially carefully.

`/improve code add a /count command` changes real code, with two differences:

- **You approve first.** Tests would run the code the model wrote, so you see the diff before anything runs. Saying no means none of it ever ran.
- **One function at a time.** Only the functions listed in `EDITABLE` in `moose_improve.py` can change, plus new ones. Search, the number check, your key, the tests and `moose_improve.py` are out of reach.

Code changes need a restart. If one ever stops Moose from starting, run `git revert HEAD` in this folder.

The automatic checks catch mistakes, not a determined attacker. Read the diff before typing `y`. That is the real protection.

Run the tests yourself with `python -m unittest discover -s tests`.

## Known limits

- **Without a Tavily key, web search is weak.** DuckDuckGo blocks scripts and Bing often returns unrelated pages, so most lookups end up on Wikipedia.
- **PDF tables can come out jumbled,** because text extraction loses the table layout. Check voltages and pinouts against the datasheet page Moose cites.
- **Scanned PDFs can't be read,** because they contain images rather than text.
- **When a search fails,** Moose says so but may still answer from its own knowledge. Treat those answers as unverified.
- **The number check isn't complete.** It doesn't catch wrong words, or a real number used in the wrong place. Always confirm voltages and pinouts against the datasheet.
- **Saved facts can go stale.** Each one has a date. Use `/forget` to remove an old one.

## Changing the model

Change the `FROM` line in `Modelfile`, then run `ollama create moose -f Modelfile`.
