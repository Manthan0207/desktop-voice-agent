# Desktop Voice Agent

An always-on voice assistant for Windows. Say the wake word, ask anything, and it answers out
loud, or does it: opens apps, sets reminders, controls music, checks the weather, searches the
web, remembers what you tell it, and finds old conversations again.

> **You:** homeboy, remind me in 10 minutes to call mom<br>
> **Agent:** *beep* Okay, I'll remind you in 10 minutes to call mom.<br>
> **You:** and which laptop did you suggest last time?<br>
> **Agent:** The Lenovo IdeaPad Slim 5 with 16 GB, about 58,000 rupees.

The default wake word is "homeboy", the project's working name; you can change it (see
[Talking to it](#talking-to-it)). The plain-English guide [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md)
explains every part and every decision.

## What's interesting about it

| | How | Measured |
|---|---|---|
| **Talks while it thinks** | The LLM's answer is streamed; each finished sentence is turned into speech while the next one is still being written | Starts speaking after the first sentence, not the whole answer |
| **You can interrupt it** | It listens while it talks. Echo cancellation removes its own voice from the mic, so it doesn't interrupt itself | Interrupted itself 1 to 6 times in 8 s without echo cancellation, **0** with it |
| **Private while asleep** | An offline wake word model (sherpa-onnx, 5 MB) runs on the PC; only your question goes online | Google speech to text got the right command 87 of 90 times, the best local model 78 |
| **Rules first, then the LLM, then you** | Clear commands go to fast rules. Otherwise the LLM may pick a tool (LangChain `@tool`), but the agent asks first ("Play lofi on YouTube?"). Risky actions always ask | Rules: 213/213 phrases right, and 92/92 new phrases they weren't built from |
| **Remembers chats** | Every chat is a thread in PostgreSQL. Hybrid search finds old ones by words (`tsvector`) and meaning (pgvector, HNSW, a local embedding model) | 30 of 30 questions found the right chat; "the holiday thing" finds the Goa trip |
| **Long chats fit any model** | Looks up each model's context window. At 70% of it (at most 32,000 tokens), the older half becomes short notes; the LLM can look up details the notes left out with a tool | Notes kept 23 of 25 facts with a 3B model, 25 of 25 with an online one |
| **Long-term memory** | "remember that my sister's name is Priya". Only what you say is saved, never web results or the LLM's own words; passwords are refused; every change can be undone | Said "I don't know" to 8 of 8 questions about things it was never told |
| **Any LLM** | Ollama on your PC, or OpenAI, Anthropic, Groq, OpenRouter, Hugging Face, switched on a Settings page without a restart | Clear spoken messages for wrong keys, limits and missing credit |

Everything is tested: **288 automatic tests** (on a temporary part of the database) and
**7 evaluation sets** that measure the parts an LLM or a model is involved in. The guide shows
each result, including what didn't work and was dropped.

## How it works

```mermaid
flowchart LR
    mic([Microphone]) --> wake["Wake word<br/>offline, sherpa-onnx"]
    wake --> stt["Speech to text<br/>Google"]
    stt --> rules{"Rules<br/>router.py"}
    rules -- clear command --> tools["Tools<br/>apps, media, reminders,<br/>weather, web, memory, chats"]
    rules -- anything else --> llm["LLM via LangChain<br/>Ollama or online"]
    llm -- picks a tool, you approve --> tools
    tools --> llm
    llm --> tts["Text to speech<br/>sentence by sentence"]
    tts --> spk([Speaker])
    spk -. you talk over it .-> barge["Barge-in<br/>echo cancellation"]
    barge --> stt
    db[("PostgreSQL + pgvector<br/>settings, reminders,<br/>memories, chats")] <--> llm
```

| Stage | Runs | File |
|---|---|---|
| Waiting for the wake word | On your PC (sherpa-onnx) | `homeboy/wakeword.py` |
| Understanding your question | Online (Google) | `homeboy/stt.py` |
| Picking a tool | On your PC (rules), else the LLM | `homeboy/router.py`, `homeboy/tools/` |
| Thinking | On your PC (Ollama) or online, your choice | `homeboy/llm.py` |
| Talking back, and hearing you interrupt | Online voice (Microsoft Edge), echo cancellation on your PC | `homeboy/tts.py`, `homeboy/speaker.py`, `homeboy/barge_in.py` |
| Remembering | PostgreSQL with pgvector, on your PC | `homeboy/storage.py`, `homeboy/chats.py`, `homeboy/chat_search.py` |

**Tech stack:** Python 3.12, uv, LangChain, Ollama (`qwen2.5:3b`, `embeddinggemma`), PostgreSQL 16 +
pgvector, psycopg 3, sherpa-onnx, Google speech to text, edge-tts, Streamlit, pystray, pytest.

## Run it

```
uv run assistant.py               # the voice agent (always listening)
uv run assistant.py --type        # same, but you type instead of talking
uv run streamlit run app.py       # chat page in the browser, and the Settings, Memory and History pages
```

It needs [Ollama](https://ollama.com) with these models:

```
ollama pull qwen2.5:3b
ollama pull embeddinggemma        # to find old chats by meaning
```

And **PostgreSQL 16** with pgvector, set up once ([details](docs/HOW_IT_WORKS.md#where-your-data-lives)):

```
uv run --with zstandard python scripts/install_pgvector.py    # in a terminal run as administrator
uv run python -m homeboy.setup_database
```

While it runs, its **face is in the tray**, next to the clock. It sleeps ("z z z"), listens, thinks
and talks along. Right-click it for Settings, Memory, History, Mute the mic, **Start with Windows**,
and Quit. To run it without a terminal window: `.venv\Scripts\pythonw.exe assistant.py`.

## Talking to it

- "homeboy" → *beep* → "what's the weather like for a run today?", or all in one go.
- Keep asking follow-ups without the wake word. Talk over it to interrupt.
- It goes back to sleep after 15 seconds of silence, or when you say "bye" or "that's all".
- Another wake word: change `WAKE_WORD`, `WAKE_WORD_PATTERN` and `WAKE_SPELLINGS` in
  `homeboy/config.py`. The offline model works with any English word.

What you can say:

- "set a timer for 5 minutes", "remind me at 5:30 pm to call mom", "what timers do I have"
- "open Spotify", "play lofi beats on YouTube", "pause", "next song", "volume up", "mute"
- "how much battery is left", "what time is it", "will it rain tomorrow", "weather in Pune"
- "search for ...", "latest news about ...", "who won ..."
- "remember that my sister's name is Priya", "what do you remember about me", "forget that"
- "do you remember the Goa trip we were planning", "which hotel did you suggest last time", "new chat"

## Settings and privacy

- **Settings page:** pick the LLM and save API keys; choose when long chats become notes.
- **Memory page:** see, edit, forget or switch off what it remembers.
- **History page:** every chat exactly as it was said; search, delete, or switch saving off.
- While asleep nothing leaves the PC. Your questions go to Google (speech to text), answers to
  Microsoft (the voice), and to an online LLM only if you choose one.
- Your data is in your own PostgreSQL database. API keys and the log are in your data folder,
  `C:\Users\<you>\AppData\Roaming\Homeboy`. Your words stay out of the log unless you switch that on.

## Tests and evaluations

```
uv run pytest                                  # 288 automatic tests
uv run python -m evals.tool_selection          # the rules: which tool for which phrase
uv run python -m evals.llm_tool_selection      # the LLM picking tools
uv run python -m evals.chat_search             # finding old chats
uv run python -m evals.chat_notes              # notes about long chats: facts kept, lost, wrong
uv run python -m evals.look_back               # looking back in a long chat
uv run python -m evals.memory_recall           # answers from memory
uv run python -m evals.wake_word               # the wake word
```

The LLM evals take a provider and a model, to compare models:
`uv run python -m evals.chat_notes huggingface openai/gpt-oss-120b`.

## Project layout

```
assistant.py        Start here: the main loop (sleep → wake → talk)
app.py              The Streamlit chat page
pages/              Settings, Memory and History pages
homeboy/
    config.py       All settings: wake word, timeouts, voice, LLM providers, prompt, long chats
    llm.py          The brain: any LLM via LangChain, streamed sentence by sentence; context windows
    router.py       Picks the tool for a command (rules, no LLM)
    tools/          The tools: apps, pc (media/volume/battery), reminders, weather, search, memory, chats
    chats.py        Chats as threads: saving, finding, and what the LLM gets of them
    tidy_chats.py   Titles, and notes about long chats, made in the background
    chat_search.py  Hybrid search: words (Postgres tsvector) and meaning (pgvector)
    storage.py      The PostgreSQL connection, settings, API keys
    tables.sql      All database tables
    wakeword.py     Offline wake word (sherpa-onnx)
    stt.py, tts.py  Speech to text (Google), text to speech (Microsoft Edge voices)
    speaker.py      Plays speech, hears the mic at the same time, can stop mid-word
    barge_in.py     Notices you talking over it (removes its own voice from the mic first)
    tray.py         The face next to the clock, and its menu
    errors.py       Turns LLM errors into clear sentences
evals/              Evaluation sets (see above)
tests/              Automatic tests
docs/               HOW_IT_WORKS.md: the plain-English guide
```

## What's next

- Pick a stronger main model, and test the LLM parts on it (the guide's results use a 3B local model
  and a free online one).
- **Multi-step tasks** ("find a recipe and set a timer for it"), with your approval for risky steps.
- A voice made on your PC (Piper or Kokoro), so it can talk without internet.
- More memory features, and last, an animated character.

The full plan and the **known issues** are in [the guide](docs/HOW_IT_WORKS.md#known-issues).
