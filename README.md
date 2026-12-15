# Homeboy

An always-on voice assistant for your PC. Say **"homeboy"** and ask anything, e.g. "homeboy, what time is it?"

New here? Read [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) for how Homeboy works, step by step.

## Run it

```
uv run assistant.py               # the voice assistant (always listening)
uv run streamlit run app.py       # chat page in the browser (click to talk, or type)
```

You need [Ollama](https://ollama.com) running with the model downloaded:

```
ollama pull qwen2.5:1.5b
```

To use an online model instead, set `LLM_PROVIDER = "openrouter"` in `homeboy/config.py`
and put `OPENROUTER_API_KEY=...` in a `.env` file.

## Talking to it

- "homeboy" → "Yo, what's up?" → "what's the weather like for a run today?"
- Or in one go: "homeboy, what's the weather like for a run today?"
- Keep asking follow-ups without saying the wake word again.
- While Homeboy is answering, just talk over it to interrupt. It stops and answers what you just said.
  (Pressing any key in its terminal window also works.)
- It goes back to sleep after 15 seconds of silence, or when you say "bye", "go to sleep" or "that's all".

## Project layout

```
assistant.py        Start here: the voice assistant's main loop (sleep → wake → talk)
app.py              The Streamlit chat page
homeboy/
    config.py       All settings: wake word, timeouts, voice speed, LLM model, prompt
    stt.py          Speech to text: listens on the mic (Google)
    tts.py          Text to speech: turns text into audio (Microsoft Edge voices, online)
    speaker.py      Plays speech in the background, hears the mic at the same time, can stop mid-word
    barge_in.py     Notices you talking over Homeboy (removes its own voice from the mic first)
    interrupt.py    Backup interrupt: a key press
    llm.py          The brain: streams the LLM's answer sentence by sentence (Ollama or OpenRouter)
    phrases.py      Checks what you said: the wake word? goodbye?
    wakeword.py     Offline wake word detector (Picovoice, unused for now)
wakewords/          Wake word model files go here
experiments/        Small test scripts, e.g. the echo cancellation test
docs/               HOW_IT_WORKS.md: the plain-English guide
```

Each file in `homeboy/` can be run on its own to test that one part, for example
`uv run python -m homeboy.tts` says a test sentence, and
`uv run python -m homeboy.speaker` shows speech being cut off.

## How it works

| Stage | Runs | File |
|---|---|---|
| Waiting for "homeboy" | Cloud (Google) | `stt.py` + `phrases.py` |
| Understanding your question | Cloud (Google) | `stt.py` |
| Thinking | Local (Ollama, `qwen2.5:1.5b`) | `llm.py` |
| Talking back | Cloud (Microsoft Edge voices) | `tts.py` + `speaker.py` |

Homeboy starts speaking as soon as the first sentence of the answer is ready,
and turns the next sentence into audio while the current one plays.

While asleep, Homeboy sends what it hears to Google to spot the word "homeboy".

## Experiments

`uv run python -m experiments.echo_test` checks whether Homeboy could hear you while it's
talking without hearing itself. It plays Homeboy's voice; stay quiet for 5 seconds, then talk
over it. Echo cancellation removes Homeboy's own voice from the microphone, and the script
shows when Homeboy would have stopped to listen to you.

## Planned: offline wake word

`homeboy/wakeword.py` is an offline wake word detector that `assistant.py` uses if it starts.
It is written for Picovoice Porcupine, but Picovoice ended its free tier on June 30, 2026,
so it stays off (leave `PICOVOICE_ACCESS_KEY` empty). The plan is to swap it for a
custom "homeboy" model trained with openWakeWord, which is free and runs on your PC.
