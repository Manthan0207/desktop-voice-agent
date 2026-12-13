# Homeboy

An always-on voice assistant for your PC. Say **"homeboy"** and ask anything, e.g. "homeboy, what time is it?"

## Run it

```
uv run assistant.py               # the voice assistant (always listening)
uv run streamlit run app.py       # chat page in the browser (click to talk, or type)
```

You need `OPENROUTER_API_KEY=...` in a `.env` file.

## Talking to it

- "homeboy" → "Yo, what's up?" → "what's the weather like for a run today?"
- Or in one go: "homeboy, what's the weather like for a run today?"
- Keep asking follow-ups without saying the wake word again.
- It goes back to sleep after 15 seconds of silence, or when you say "bye", "go to sleep" or "that's all".

## Project layout

```
assistant.py        Start here: the voice assistant's main loop (sleep → wake → talk)
app.py              The Streamlit chat page
homeboy/
    config.py       All settings: wake word, timeouts, voice speed, LLM model, prompt
    stt.py          Speech to text: listens on the mic (Google)
    tts.py          Text to speech: talks with your Windows voice (offline)
    llm.py          The brain: sends the conversation to the LLM (OpenRouter)
    phrases.py      Checks what you said: the wake word? goodbye?
    wakeword.py     Offline wake word detector (Picovoice, unused for now)
wakewords/          Wake word model files go here
```

Each file in `homeboy/` can be run on its own to test that one part, for example
`uv run python -m homeboy.tts` says a test sentence.

## How it works

| Stage | Runs | File |
|---|---|---|
| Waiting for "homeboy" | Cloud (Google) | `stt.py` + `phrases.py` |
| Understanding your question | Cloud (Google) | `stt.py` |
| Thinking | Cloud (OpenRouter) | `llm.py` |
| Talking back | Offline (Windows voices) | `tts.py` |

While asleep, Homeboy sends what it hears to Google to spot the word "homeboy".

## Planned: offline wake word

`homeboy/wakeword.py` is an offline wake word detector that `assistant.py` uses if it starts.
It is written for Picovoice Porcupine, but Picovoice ended its free tier on June 30, 2026,
so it stays off (leave `PICOVOICE_ACCESS_KEY` empty). The plan is to swap it for a
custom "homeboy" model trained with openWakeWord, which is free and runs on your PC.
