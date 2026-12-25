# Homeboy

An always-on voice assistant for your PC. Say **"homeboy"** and ask anything, e.g. "homeboy, what time is it?"

New here? Read [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) for how Homeboy works, step by step.

## Run it

```
uv run assistant.py               # the voice assistant (always listening)
uv run assistant.py --type        # same, but you type instead of talking
uv run streamlit run app.py       # chat page in the browser, and the Settings page
```

You need [Ollama](https://ollama.com) running with the model downloaded:

```
ollama pull qwen2.5:3b
```

While the voice assistant runs, its **face is in the tray**, next to the clock (it may be behind
the `^` arrow; drag it out to keep it visible). It sleeps ("z z z"), listens, thinks and talks along.
Right-click it for Settings, Memory, History, Mute the mic, **Start with Windows**, and Quit.

To run it without a terminal window: `.venv\Scripts\pythonw.exe assistant.py`
(that's also what "Start with Windows" does).

It also needs **PostgreSQL 16** with pgvector for your settings, reminders, memories and chats.
Set it up once ([details](docs/HOW_IT_WORKS.md#where-your-data-lives)):

```
uv run --with zstandard python scripts/install_pgvector.py    # in a terminal run as administrator
uv run python -m homeboy.setup_database
ollama pull embeddinggemma                                    # to find old chats by meaning
```

To use a different model, open the **Settings** page (from the tray menu, or
`uv run streamlit run app.py`, then "settings" in the sidebar). You can pick any Ollama model you've downloaded, or an
online one from OpenAI, Anthropic, Groq or OpenRouter with your own API key.
A running Homeboy uses the new model from your next question, no restart needed.

If something's wrong (a wrong key, a limit reached, no credit, Ollama not running, no internet),
Homeboy tells you what it is and what to do, out loud and as a Windows notification.

Your data is in your own PostgreSQL database. API keys and the log are in your data folder, not in the project:
`C:\Users\<you>\AppData\Roaming\Homeboy` (set `HOMEBOY_DATA_DIR` to use another folder).

## Talking to it

- "homeboy" → *beep* → "what's the weather like for a run today?"
- Or in one go: "homeboy, what's the weather like for a run today?"
- Keep asking follow-ups without saying the wake word again.
- While Homeboy is answering, just talk over it to interrupt. It stops and answers what you just said.
  (Pressing any key in its terminal window also works.)
- It goes back to sleep after 15 seconds of silence, or when you say "bye", "go to sleep" or "that's all".

It can also do things:

- "set a timer for 5 minutes", "remind me at 5:30 pm to call mom", "what timers do I have"
- "open Spotify", "open YouTube", "play lofi beats on YouTube"
- "pause", "next song", "volume up", "set volume to 40", "mute"
- "how much battery is left", "what time is it"
- "will it rain tomorrow", "weather in Pune" (no city = `HOME_CITY` in config)
- "search for ...", "latest news about ...", "who won ..."
- "remember that my sister's name is Priya", "what do you remember about me", "forget that"

Memories are kept across restarts. See and edit them on the **Memory** page
(`uv run streamlit run app.py`, then "memory" in the sidebar), or switch memory off there.
Only what *you* say after "remember" is saved: web results and LLM answers never are,
and passwords, PINs and card numbers are refused. More in
[the guide](docs/HOW_IT_WORKS.md#long-term-memory).

Chats are saved too. "do you know about the project we were working on" finds the right one and
goes on with it, also after a restart; if several fit, Homeboy asks which one. "which laptop did you
suggest me last time" answers from the old chat without leaving this one. "new chat" starts
fresh. Voice and the browser chat page share the same chats. The **History** page shows everything as it was said, and lets you search, delete or switch
it off. More in [the guide](docs/HOW_IT_WORKS.md#chats-short-term-memory).

Commands are picked by simple rules first (instant and certain). If no rule matches, the LLM
may pick a tool, but Homeboy **asks you first** ("Play lofi on YouTube?") and only does it on a
clear yes. Only looking in your old chats needs no question, and risky actions always ask. See
[section 6 of the guide](docs/HOW_IT_WORKS.md#6-tools-how-homeboy-does-things) for how it works and how it stays safe.

## Project layout

```
assistant.py        Start here: the voice assistant's main loop (sleep → wake → talk)
app.py              The Streamlit chat page
pages/settings.py   The Settings page: choose the LLM, save API keys
pages/memory.py     The Memory page: see, edit and forget what Homeboy remembers
pages/history.py    The History page: your chats, exactly as they were said
homeboy/
    config.py       All settings: wake word, timeouts, voice speed, LLM providers, prompt
    storage.py      Where your data lives: the PostgreSQL connection, settings, API keys
    tables.sql      All database tables
    setup_database.py  Makes the database, once
    chat_search.py  Hybrid search: finds old chats by words and by meaning (pgvector)
    stt.py          Speech to text: listens on the mic (Google)
    tts.py          Text to speech: turns text into audio (Microsoft Edge voices, online)
    speaker.py      Plays speech in the background, hears the mic at the same time, can stop mid-word
    barge_in.py     Notices you talking over Homeboy (removes its own voice from the mic first)
    interrupt.py    Backup interrupt: a key press
    tray.py         The face next to the clock, and its menu
    icons.py        Draws the face: sleeping, listening, thinking, talking, muted
    chats.py        Your chats: saving, finding, and what the LLM gets of them
    tidy_chats.py   Titles, and notes about long chats, made in the background
    errors.py       Turns LLM errors into clear sentences ("Your Groq key is missing...")
    status.py       What Homeboy is doing right now, and whether the mic is muted
    startup.py      Start with Windows, and only one Homeboy at a time
    llm.py          The brain: streams the LLM's answer sentence by sentence (Ollama, OpenAI, Anthropic, Groq, OpenRouter)
    phrases.py      Checks what you said: the wake word? goodbye? a clear yes?
    router.py       Picks the tool for a command (rules, no LLM)
    tools/          The tools: apps, pc (media/volume/battery), reminders, weather, search, memory
    wakeword.py     Offline wake word: hears "homeboy" on your PC (sherpa-onnx)
evals/              Test sets: uv run python -m evals.tool_selection (router),
                    uv run python -m evals.llm_tool_selection (the LLM picking tools),
                    uv run python -m evals.chat_search (finding old chats),
                    uv run python -m evals.chat_notes (notes about long chats),
                    uv run python -m evals.memory_recall (answers from memory),
                    uv run python -m evals.wake_word (wake word)
tests/              Automatic tests: uv run pytest (they use a temporary part of the database)
scripts/            install_pgvector.py: adds pgvector to PostgreSQL on Windows
experiments/        Small test scripts, e.g. the echo cancellation test
docs/               HOW_IT_WORKS.md: the plain-English guide
```

Each file in `homeboy/` can be run on its own to test that one part, for example
`uv run python -m homeboy.tts` says a test sentence, and
`uv run python -m homeboy.speaker` shows speech being cut off.

## How it works

| Stage | Runs | File |
|---|---|---|
| Waiting for "homeboy" | Local (sherpa-onnx) | `wakeword.py` |
| Understanding your question | Cloud (Google) | `stt.py` |
| Thinking | Local (Ollama, `qwen2.5:3b`) | `llm.py` |
| Talking back | Cloud (Microsoft Edge voices) | `tts.py` + `speaker.py` |

Homeboy starts speaking as soon as the first sentence of the answer is ready,
and turns the next sentence into audio while the current one plays.

While asleep, nothing leaves your PC: a small offline model listens for "homeboy"
(it downloads once, about 5 MB, on first start). It beeps, records what you say with
it, and only that question goes to Google. If the offline model can't start, Homeboy falls back to sending what
it hears to Google to spot the wake word. Test it with your voice:
`uv run python -m homeboy.wakeword`.

## Experiments

`uv run python -m experiments.echo_test` checks whether Homeboy could hear you while it's
talking without hearing itself. It plays Homeboy's voice; stay quiet for 5 seconds, then talk
over it. Echo cancellation removes Homeboy's own voice from the microphone, and the script
shows when Homeboy would have stopped to listen to you.

## Planned

In order (details in [the guide](docs/HOW_IT_WORKS.md#whats-next-in-order)):

1. ~~Speech to text on your PC~~: measured, and Google stays for now. It got the right command
   87 of 90 times; the best local model 78, mostly mishearing Indian names and places
   ("Ahmedabad" → "a metabod"). Later: a local model as the offline fallback, and "hotwords"
   to help with names. Details in [the guide](docs/HOW_IT_WORKS.md#speech-to-text-google-or-on-your-pc).
2. ~~Start with Windows, plus a tray icon~~: done.
3. ~~Small fixes~~: done (rounder reminder times, private log, clear error messages, switching
   models without a restart).
4. **Homeboy's voice made on your PC**, optional. Today Microsoft's online service makes the voice,
   so without internet Homeboy can't talk. Piper and Kokoro are free programs that do it offline.
5. **Multi-step tasks** ("find a recipe and set a timer for it"): an agent that plans several
   tool calls, each risky one approved by you. Needs a stronger model and a design talk first.
6. **The rest of the memory list** (below).
7. **A character body**, last of all.

**Later, for memory** (details in [the guide](docs/HOW_IT_WORKS.md#later-for-memory)):

- Redaction: hide secrets instead of refusing them, in memories, the log, and text sent to online LLMs.
- Suggested memories: the LLM spots facts and asks "Want me to remember that?" (Mem0-style
  add / update / delete / nothing), once a stronger model is available. Always with your yes.
- Search memories instead of sending all of them, past about 50.
- Show which memory an answer used.
- A private chat mode that doesn't use or save memory.
- Projects: chats and memories grouped together.
