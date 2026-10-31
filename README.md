# Moose

A local AI assistant for hardware projects. It runs Llama 3.1 through Ollama, keeps notes, and looks things up online. It needs Ollama, Python and the small `pypdf` package, which `setup.bat` installs.

## Setup

1. Install [Ollama](https://ollama.com) and [Python](https://python.org).
2. Double-click `setup.bat`. It downloads about 5 GB.
3. Double-click `moose.bat` to chat.
4. For proper web search, get a free key at [tavily.com](https://tavily.com) and type `/key tvly-yourkey` in Moose. Without one, Moose falls back to basic search.

You can also ask a single question: `moose.bat what is the ESP32-S3 flash size?`

## Using it

- `remember that the servo needs 5V` saves a note. Messages starting with remember, note, take a note, write down or don't forget all work.
- Ask a question and Moose checks its memory, then searches online if it needs to.
- Useful answers from the web are saved, so the next ask is faster.

| Command | What it does |
|---|---|
| `/notes` or `/notes word` | Show memory, or search it |
| `/forget 3` | Delete memory 3 |
| `/clear` | Forget this chat but keep memory |
| `/key KEY` | Save your Tavily search key |
| `/quit` | Leave |

Memory is in `data/memory.db`. Back that file up to keep what Moose knows.

## How it works

Python makes the decisions and Llama only writes the text. Small models can claim to have saved or searched without doing it, so that part is left to code.

- **Notes** are saved by code, not by the model.
- **Searches** are triggered by code after a quick "does this need the web?" step.
- **Learning** means saving facts to memory and recalling them later. The model file itself never changes.
- **Facts about Moose and Made** are in `ABOUT_FACTS` in `moose.py`. They're added only when a question calls for them, because small models tend to repeat anything in their system prompt.
- **Number check:** an answer containing numbers that aren't in the web results gets a warning and isn't saved.

The terminal look is in `moose_ui.py`, including the moose pixel art. When the output is piped, Moose prints plain text instead.

## Known limits

- **Without a Tavily key, web search is weak.** DuckDuckGo blocks scripts and Bing often returns unrelated pages, so most lookups end up on Wikipedia.
- **PDF tables can come out jumbled,** because text extraction loses the table layout. Check voltages and pinouts against the datasheet page Moose cites.
- **Scanned PDFs can't be read,** because they contain images rather than text.
- **When a search fails,** Moose says so but may still answer from its own knowledge. Treat those answers as unverified.
- **The number check isn't complete.** It doesn't catch wrong words, or a real number used in the wrong place. Always confirm voltages and pinouts against the datasheet.
- **Saved facts can go stale.** Each one has a date. Use `/forget` to remove an old one.

## Changing the model

Change the `FROM` line in `Modelfile`, then run `ollama create moose -f Modelfile`.
