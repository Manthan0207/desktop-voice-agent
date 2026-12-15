# How Homeboy works

A plain-English guide to what Homeboy is made of, how a conversation flows,
and how it handles the tricky cases. Last updated: 13 December 2026.

---

## 1. What Homeboy is

Homeboy is a voice assistant that runs on your PC. You say "homeboy", ask a
question out loud, and it answers out loud. No clicking.

It is built from four parts, like a person:

| Part | What it does | Tool we use | Runs where |
|---|---|---|---|
| Ears | Turns your speech into text | Google speech recognition (`SpeechRecognition` library) | Online |
| Brain | Thinks of an answer | `qwen2.5:1.5b` through **Ollama** | On your PC |
| Mouth | Turns the answer into speech | **edge-tts** (Microsoft Edge voices) | Online |
| Echo filter | Removes Homeboy's own voice from the mic, so you can talk over it | **pywebrtc-audio** (WebRTC echo cancellation) | On your PC |

---

## 2. The flow, step by step

```
 ┌─────────────┐  "homeboy"   ┌─────────────┐  your question  ┌───────────────┐
 │ 1. SLEEPING │ ───────────► │  2. AWAKE   │ ──────────────► │ 3. THINKING   │
 │ waits for   │              │ waits for   │                 │ 4. TALKING    │
 │ "homeboy"   │              │ a question  │ ◄────────────── │ (at the same  │
 └─────────────┘              └─────────────┘  answer done,   │  time)        │
        ▲                            │         or you         └───────────────┘
        │   15 s of silence, or "bye"│         interrupted
        └────────────────────────────┘
```

1. **Sleeping.** Homeboy listens all the time. Everything it hears is sent to
   Google and turned into text. If the text contains "homeboy", it wakes up.
   Otherwise it ignores it and keeps listening.
2. **Awake.** If you only said "homeboy", it says "Yo, what's up?" and waits for
   your question. If you said "homeboy, what time is it", it already has the
   question and goes straight on.
3. **Thinking.** Your question, plus the recent conversation, goes to the LLM
   (the brain). It writes the answer a few words at a time.
4. **Talking.** Each finished sentence is spoken right away, while the LLM is
   still writing the next one.
5. **Again.** After answering, Homeboy listens for your next question. You don't
   need to say "homeboy" again during a conversation.
6. **Back to sleep** after 15 seconds of silence, or if you say "bye",
   "go to sleep", "that's all", "never mind" and similar.

---

## 3. How Homeboy talks quickly

Two tricks make Homeboy start talking about 2.5 seconds after you stop.

### Trick 1: streaming the answer

The LLM doesn't send its answer all at once. It sends small pieces of a few
letters each. Homeboy collects them, and as soon as a full sentence is ready
(it ends with `.`, `!` or `?`), that sentence goes off to be spoken.

```
LLM pieces:  "The ca" "pital of" " Japan is" " Tokyo." " It's" " huge."
                                                 │                 │
Sentences:                       "The capital of Japan is Tokyo."  "It's huge."
                                       ↓ spoken now                ↓ spoken next
```

This lives in `stream_reply()` in `homeboy/llm.py`.

### Trick 2: a speaker with two helpers

Turning a sentence into sound takes about a second (edge-tts is online). So the
speaker (`homeboy/speaker.py`) uses two helpers, called threads, that work at
the same time:

```
say("...") ──► [sentences waiting] ──► MAKER ──► [sounds waiting] ──► PLAYER ──► speakers
                                    (text → sound)                 (plays it in
                                                                    0.04 s pieces)
```

While the player is playing sentence 1, the maker is already preparing
sentence 2. So there are no gaps between sentences.

### Keeping the brain awake

Ollama takes about 6 seconds to load the model the first time, but only about
2 seconds to answer once it's loaded. So:
- Homeboy loads the model when it starts (`warm_up()`), so your first question
  isn't slow.
- It tells Ollama to keep the model in memory for 30 minutes after the last
  question (`OLLAMA_KEEP_ALIVE` in `config.py`). While loaded it uses about
  1.2 GB of RAM.

---

## 4. Interrupting Homeboy

You can cut Homeboy off while it's talking. When that happens:

1. The sound stops at once. The player only plays tiny 10 ms pieces and
   checks for "stop" between them.
2. The LLM is told to stop writing the rest of the answer.
3. Anything that was waiting to be said is thrown away.
4. Only the sentences you actually heard are saved in the conversation, plus a
   note: "the user interrupted me here". So the LLM knows where you cut it off.
5. Homeboy answers what you said while interrupting.

**How you interrupt:** just start talking while Homeboy answers. Pressing any
key in its terminal window also works, as a backup.

**How it works inside (`speaker.py` and `barge_in.py`):**

- The player plays **and** records in the same loop, 10 ms at a time, at 16,000
  samples per second. So it always knows which bit of its own voice the mic
  was hearing at each moment. When there's nothing to say, it plays silence,
  so the two stay in step.
- Every 10 ms of mic sound goes through the echo filter, then through the
  three checks from section 5 (sounds like speech, clearly louder than the
  room, for 200 ms in a row).
- While Homeboy is quiet, it keeps measuring the room's background noise,
  so "louder than the room" stays right if the room gets noisier.
- When the checks pass, it stops talking and **keeps recording you** until
  you've been quiet for 0.8 seconds. It also keeps the half second from just
  before it noticed you, so your first word isn't cut off. That recording is
  sent to Google to turn into text, and becomes your next question.
- If you start with "homeboy, ...", the wake word is removed from the question.
- Only answers can be interrupted. Short lines like "Yo, what's up?" and the
  goodbye always play to the end.
- It costs about 4% of one CPU core, all the time, because the echo filter
  runs nonstop.

That's harder than it sounds, because of the next problem.

---

## 5. How Homeboy ignores its own voice

### The problem

When Homeboy talks through your laptop speakers, the microphone hears it too.
If Homeboy listened for "someone is talking" while it talks, it would hear
itself and keep interrupting itself.

### How ChatGPT and Claude's voice modes solve it

They use **acoustic echo cancellation (AEC)**, the same thing Zoom and Google
Meet use. The idea is simple:

> Homeboy knows exactly what sound it is sending to the speakers.
> So it can predict how that sound will arrive at the microphone,
> and subtract it. What's left is mostly *your* voice.

```
   what Homeboy plays ──────────────────────────┐ (the "reference")
          │                                      ▼
          ▼                              ┌────────────────┐
      speakers ─► room ─► microphone ──► │ echo canceller │ ──► mostly your voice
                           (hears you    └────────────────┘
                            + Homeboy)
```

For this to work, the played sound and the recorded sound must stay in step.
So the plan is to play and record in the same loop, 10 milliseconds at a time.

### Deciding "the user is talking"

Removing the echo isn't quite enough. A tiny bit of echo is always left, and
the voice detector (which judges the *shape* of the sound, not how loud it is)
still thinks that leftover sounds like speech. So we use three checks
together, and all three must be true for 0.2 seconds in a row:

| Check | Why |
|---|---|
| Echo removed first | Homeboy's own voice is mostly gone |
| Voice detector says "speech" (chance > 50%) | It sounds like a person talking, not a fan or a door |
| At least 10 dB louder than the room's background noise | You are close to the mic. The leftover echo is as quiet as the room |

### What the test showed (13 Dec 2026, laptop speakers, nobody talking)

| | Result |
|---|---|
| Delay before Homeboy's voice reaches the mic | about 190 ms |
| How loud the echo was | about 14 dB above the room noise (fairly weak) |
| After echo cancellation | down to the room noise level |
| Times it would interrupt itself, **without** echo cancellation | 1 to 6 times in 8 seconds |
| Times it would interrupt itself, **with** echo cancellation + the three checks | **0** |

Still to test: your own voice talking over Homeboy, and loud speaker volume.
Run `uv run python -m experiments.echo_test` for that.

### Backup plan

On very loud speakers, Bluetooth speakers or echoey rooms, some echo can get
through. The backup: saying the wake word "homeboy" always interrupts.
Homeboy never says its own name, so its own echo can't trigger it. This needs
the offline wake word model (step 5).

---

## 6. Other cases and how they're handled

| Situation | What Homeboy does |
|---|---|
| You say something without "homeboy" while it sleeps | Ignores it, keeps sleeping |
| Google hears "home boy", "Home-boy" or "homie" | Still counts as the wake word |
| "I went home today" | Not the wake word ("home" alone doesn't count) |
| You go quiet for 15 seconds | Goes back to sleep without saying anything |
| It hears you but can't understand the words | Says "Sorry, didn't catch that." Two misses in a row and it gives up and sleeps |
| You say "bye" or "that's all" | Says goodbye and sleeps |
| A long sentence that contains "bye" ("how do you say bye bye in French") | Treated as a real question, not a goodbye. Goodbyes are 5 words or fewer |
| The LLM answers with markdown (`**bold**`, `# headings`, links) | Symbols are removed before speaking, so it doesn't read out "asterisk" |
| Ollama isn't running, or there's no internet for the brain | Says "Sorry, I couldn't reach my brain just now" instead of crashing |
| The LLM returns an empty answer | Says "Hmm, I've got nothing on that one." |
| No internet for the voice | Prints an error and stays silent for that sentence |
| Mic unplugged or any other error | Prints the error, waits 2 seconds, keeps running |
| Ctrl+C | Quits cleanly |

### A crash we found and fixed

Homeboy used to crash at startup every time. Two parts were starting the
audio system at the same moment, from different threads: the speaker and the
mic calibration. The audio system (PortAudio) can't handle that. The fix: the
speaker opens its sound device at the very start, on the main thread, before
its helpers start. Since step 4 the speaker keeps the mic open all the time
too, and Google's listening opens it a second time; Windows allows that.

### Conversation memory

Homeboy remembers the conversation while the program runs, including across
naps, but forgets it when you close it. Only the last 20 messages are sent to
the LLM (`MAX_HISTORY`), to keep it fast. Each time, it also tells the LLM the
current date and time.

---

## 7. Why we picked each tool

| Need | Picked | Instead of | Why |
|---|---|---|---|
| Brain | Ollama + `qwen2.5:1.5b` | OpenRouter free models | Runs on your PC, free, private. About 0.5 to 3.4 s per answer vs about 8 s online. Answers are simpler, though. OpenRouter is still one setting away (`LLM_PROVIDER`) |
| Voice | edge-tts | pyttsx3 (Windows voices) | Sounds natural instead of robotic. Free. Needs internet |
| Echo cancellation | pywebrtc-audio | LiveKit | Same quality in our test, 0.7 MB instead of 26 MB, includes a voice detector |
| Wake word (now) | Google speech recognition | Picovoice Porcupine | Picovoice ended its free plan on 30 June 2026 |
| Wake word (later) | openWakeWord | Picovoice | Free, runs on your PC, and we can train our own "homeboy" |

**About "training the homeboy model":** this is not a language model and not a
voice. It's a tiny audio detector (a few hundred KB) that only answers one
question, many times a second: "was the sound *homeboy* just said?" It is
trained for free in a Google Colab notebook from computer-generated voices.

---

## 8. Files and how to run things

```
assistant.py            Start here: sleep → wake → talk loop, and interrupting
app.py                  Browser chat page (Streamlit)
homeboy/
    config.py           ALL settings: wake word, voice, speed, model, timeouts, prompt
    stt.py              Ears: mic → text (Google)
    llm.py              Brain: streams the answer sentence by sentence
    tts.py              Mouth: text → sound (edge-tts)
    speaker.py          Plays sound and hears the mic together, can stop mid-word
    barge_in.py         "Is the user talking over me?" (echo filter + 3 checks)
    interrupt.py        Backup interrupt: a key press
    phrases.py          "Was that the wake word?" / "Was that goodbye?"
    wakeword.py         Offline wake word (Picovoice, off for now)
experiments/
    echo_test.py        Tests the echo cancellation with your speakers
docs/
    HOW_IT_WORKS.md     This file
```

| To... | Run |
|---|---|
| Start the voice assistant (Ollama must be running) | `uv run assistant.py` |
| Open the chat page | `uv run streamlit run app.py` |
| Test the mic | `uv run python -m homeboy.stt` |
| Test the voice | `uv run python -m homeboy.tts` |
| Test stopping speech | `uv run python -m homeboy.speaker` |
| Test the brain | `uv run python -m homeboy.llm` |
| Test echo cancellation | `uv run python -m experiments.echo_test` |

Want to change how Homeboy behaves (voice, speed, timeouts, what it says)?
Everything is in `homeboy/config.py`.

---

## 9. Progress

| Step | What | Status |
|---|---|---|
| 1 | Local brain (Ollama) + streaming answers | Done |
| 2 | Natural voice + speech you can stop (key press) | Done |
| 3 | Echo cancellation test | Done on my side; your voice test still to do |
| 4 | Interrupt by just talking (barge-in) | Built; needs your voice test |
| 5 | Offline "homeboy" wake word (openWakeWord) | Next |

After that: tools, so Homeboy can act on the PC (open apps and websites,
search the web), and start automatically with Windows. Last of all: a body,
an animated character that walks around the screen and talks.
