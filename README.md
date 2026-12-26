# Inkling Code

A small coding agent for the Windows terminal that runs on your own computer. Give it a task in plain words and it reads your files, makes edits and runs commands, asking you before it changes anything. The model is Inkling 2 Mini, running through llama.cpp.

```
> fix the bug in average.py

● Read average.py
  └ 7 lines

● Edit average.py
  └ Change average.py +1 -1
       5 -     return total / len(number)
       5 +     return total / len(numbers)

  Apply this edit?
  Enter = yes   Esc = no   A = yes to all for this task
```

## Setup

You need Windows, about 15 GB of free memory and [Python](https://python.org).

1. Download this repo, for example to `%USERPROFILE%\inkling-code`.
2. Put Unsloth's llama.cpp build in `%USERPROFILE%\inkling-test\bin\llama`.
3. Put `Inkling-2-Mini-UD-Q3_K_XL.gguf` (13.6 GB, from huggingface.co/unsloth/Inkling-2-Mini-GGUF) in `%USERPROFILE%\inkling-test\model`.
4. Add the repo folder to your PATH, so `inkling-code` works in any folder.

To keep the model somewhere else, set `MINO_LLAMA_HOME` to the folder that holds `bin` and `model`.

## Using it

Open a terminal in your project folder and type `inkling-code` (or just `inkling`). Then type a task, like "add a --verbose flag to main.py".

Inkling works one step at a time: it lists files, reads, searches, edits, writes a file or runs a command, and then answers. Edits are shown with line numbers before they are saved, and commands are shown before they run.

| Key | At a yes/no question |
|---|---|
| Enter | Yes |
| Esc | No. You can then type why, or press Enter to skip |
| A | Yes to everything for this task |

You can type while Inkling works. Enter sends the message, and Inkling sees it at its next step. Commands like `/help` run right away; `/clear`, `/cd` and `/exit` stop the task first. The arrow keys, Home, End and Delete work, Up brings back earlier messages, and Esc clears the line. Ctrl+C stops a step.

| Command | What it does |
|---|---|
| `/help` | Show the commands |
| `/clear` | Forget this session and start fresh |
| `/undo` | Put back the last file Inkling changed. Use it again to go further back |
| `/yes` | Stop asking before edits and commands for this session. Use it again to turn asking back on |
| `/search` | Turn web search on, so Inkling can look things up online. Use it again to turn it off. `/search your question` turns it on and asks the question |
| `/context` | Show how full Inkling's memory is |
| `/files` | Show the top of this folder |
| `/note` | Show Inkling's notes for this folder; `/note TEXT` adds one, `/note clear` empties them. Inkling also takes its own notes and sees them in every session |
| `/cd PATH` | Work in another folder |
| `/exit` | Quit |

`inkling-code --window` opens it in its own window.

## Good to know

- **It suits small jobs.** Each step takes about 30 seconds to a minute on a laptop, and Inkling's memory is 8192 tokens, so old output is cut as a session grows.
- **Close big programs first.** With Godot or Fusion open, the model can run out of memory.
- **Read each edit and command before you say yes.** Inkling is a small model and makes mistakes. Commands run on your computer with your permissions, and `/undo` only puts back files it edited or wrote itself, not what a command did.
- **Web search is off until you type `/search`.** While it's on, Inkling's searches go to the internet; the model itself still runs on your computer. Web pages can contain text that tries to trick it, so be careful using `/yes` at the same time.
- **The model starts and stops by itself.** Inkling Code starts the llama.cpp server on port 8001 and stops it when you quit. If the server is already running, it uses that one and leaves it running.

## Files

| File | Purpose |
|---|---|
| `inkling_code.py` | Inkling Code: the steps, the tools and the terminal look |
| `inkling_logo.py` | The animated logo |
| `inkling-code.bat`, `inkling.bat` | Start it from any folder |
| `inkling_chat.py` | Starts and talks to the model. Also an older terminal chat (it calls itself Mino), started with `inkling-chat.bat` |
| `inkling_chat_ui.py`, `inkling_improve.py`, `persona.json`, `setup.bat` | Parts of that older chat |

To use another model, change `MODEL_FILE` and `SERVER_ARGS` at the top of `inkling_chat.py`.
