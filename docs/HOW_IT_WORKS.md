# How Desktop Voice Agent works

A plain-English guide to what the agent is made of, how a conversation flows,
and how it handles the tricky cases. Last updated: 26 December 2026.

In the code the agent still has its working name, Homeboy: the `homeboy/` folder, the data folder
`AppData\Roaming\Homeboy`, and the default wake word "homeboy" (you can change it in `homeboy/config.py`).

---

## 1. What the agent is

The agent is a voice assistant that runs on your PC. You say "homeboy", ask a
question out loud, and it answers out loud. No clicking.

It is built from five parts, like a person:

| Part | What it does | Tool we use | Runs where |
|---|---|---|---|
| Ears | Turns your speech into text | Google speech recognition (`SpeechRecognition` library) | Online |
| Brain | Thinks of an answer | `qwen2.5:3b` through **Ollama** | On your PC |
| Mouth | Turns the answer into speech | **edge-tts** (Microsoft Edge voices) | Online |
| Echo filter | Removes the agent's own voice from the mic, so you can talk over it | **pywebrtc-audio** (WebRTC echo cancellation) | On your PC |
| Hands | Does things: opens apps, sets timers, checks the weather (section 6) | Our own rules + small tools | On your PC (weather and search go online) |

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

1. **Sleeping.** The agent listens all the time, but **on your PC only**: a small
   offline model (`wakeword.py`) listens for "homeboy". Nothing is sent anywhere
   until you say it. When it hears it, it beeps.
2. **Awake.** It records what you say with the wake word, so "homeboy, what time
   is it" works in one go, and so does "homeboy" … *beep* … "what time is it".
   Only that recording goes to Google to be turned into text. If you only said
   "homeboy", it waits for your question.
   (If the offline model can't start, the agent falls back to the old way: everything
   it hears goes to Google to spot "homeboy".)
3. **Thinking.** First the **router** checks if it's a command for a tool
   ("open Spotify", "set a timer for 5 minutes"). If so, the tool does it
   (section 6). If not, your question, plus the recent conversation, goes to
   the LLM (the brain). It writes the answer a few words at a time.
4. **Talking.** Each finished sentence is spoken right away, while the LLM is
   still writing the next one.
5. **Again.** After answering, the agent listens for your next question. You don't
   need to say "homeboy" again during a conversation.
6. **Back to sleep** after 15 seconds of silence, or if you say "bye",
   "go to sleep", "that's all", "never mind" and similar.

### The face next to the clock

While the voice assistant runs, a small animated face sits in the tray (`tray.py`,
drawn in code by `icons.py`):

| Face | Meaning |
|---|---|
| Purple, eyes closed, an orange "z" floating up | Asleep, waiting for "homeboy" |
| Green, blinking, with sound waves | Listening to you |
| Orange, eyes wandering | Thinking (or still starting up) |
| Blue, mouth moving | Talking |
| Red, crossed-out eyes | The mic is muted |

Right-click it for the menu:

- **Settings**, **Memory** and **History** open those pages. The first time takes up to 15 seconds,
  because their little web server starts then. Only your own PC can open them.
- **Mute the mic** really closes the microphone (we checked with Windows' own list of
  recording programs). If you mute while talking, the half-recorded sound is thrown
  away, never sent to Google. The agent finishes its answer first, and reminders are
  still said out loud.
- **Start with Windows** is off until you tick it. It adds the agent to your own startup
  programs (no admin rights), without a terminal window. Unticking removes it, and
  you can also see it in Task Manager under "Startup apps".
- **Quit** stops everything.

Without a terminal window you can't press a key to interrupt, so just talk over it.
Problems then show up as a Windows notification and in `homeboy.log`.

The animation costs less than 1% of one CPU core. To see all the faces:
`uv run python -m homeboy.tray`.

---

## 3. How the agent talks quickly

Two tricks make the agent start talking about 2.5 seconds after you stop.

### Trick 1: streaming the answer

The LLM doesn't send its answer all at once. It sends small pieces of a few
letters each. The agent collects them, and as soon as a full sentence is ready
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
- The agent loads the model when it starts (`warm_up()`), so your first question
  isn't slow.
- It tells Ollama to keep the model in memory for 30 minutes after the last
  question (`OLLAMA_KEEP_ALIVE` in `config.py`). While loaded it uses about
  2.2 GB of RAM.

### Choosing a different brain (the Settings page)

Open `uv run streamlit run app.py` and click "settings" in the sidebar. There you:
1. Pick a provider: Ollama (on your PC), OpenAI, Anthropic, Groq, OpenRouter or Hugging Face.
2. Paste an API key for online providers. It's saved, then only its last 4
   letters are ever shown again.
3. Pick a model. The list comes from the provider itself, so new models show up
   on their own. For Ollama it's the models you've downloaded.
4. Press **Test** to check it works and see how fast it is, then **Save**.
5. That's it: a running the agent uses it from your next question. Leaving an Ollama
   model also frees its memory (about 2 GB for the 3B one).

Under "Long chats" you can change when a chat's older part becomes notes (at most 32,000 tokens
at first) and how long those notes may be (800 words). The page shows what that means for your
model. Why these numbers: see "Chats" in section 7.

How it works: Ollama, OpenAI, Groq, OpenRouter and Hugging Face all speak the same OpenAI-style
API, so one `ChatOpenAI` handles them; only the address, key and model change.
Anthropic uses `ChatAnthropic`. Both come from LangChain and work the same way,
so the rest of the code doesn't care which brain is used.

Whichever model you pick, it only talks. Tools are still chosen by the rules
(section 6), so an online model can't open apps or change anything.

### Where your data lives

| Where | What's in it |
|---|---|
| **PostgreSQL**, database `homeboy` | Settings, reminders, memories and chats (all tables: `homeboy/tables.sql`) |
| `.env` in your data folder | API keys and the database password |
| `homeboy.log` in your data folder | What the agent did |

The data folder is `C:\Users\<you>\AppData\Roaming\Homeboy`, separate from the code: updating
the code never touches your data, and your keys can't end up in git. (`HOMEBOY_DATA_DIR` changes it.)

**Setting up the database, once.** You need PostgreSQL 16 on this PC.

1. Add pgvector (search by meaning). In a terminal opened with "Run as administrator":
   `uv run --with zstandard python scripts/install_pgvector.py`
2. Make the agent's database. In a normal terminal: `uv run python -m homeboy.setup_database`
   (it asks for the password of the `postgres` user, and doesn't save it)
3. For the search by meaning: `ollama pull embeddinggemma`

The agent gets its own database user with a random password. That user can't touch your other
databases. In **pgAdmin** you'll find everything under Databases → homeboy → Schemas → public → Tables.

**Why PostgreSQL?** We started with SQLite, a single file, which is simpler for one person
on one PC. PostgreSQL is what most server applications use, it searches by words and by
meaning in one database (hybrid search), and it's ready if the agent ever serves more people.
The price: it has to be running. If it isn't, the agent waits 30 seconds when it starts, then
says so and stops. A reminder that's due is still said if the database fails meanwhile.

**Installed or in Docker?** The installed one used 22 MB of memory here. Docker on Windows starts
a whole Linux system for it, which by default may take up to half of the PC's memory.

---

### The offline wake word

`wakeword.py` uses **sherpa-onnx keyword spotting** with a ready-made English
model (about 5 MB, trained by the sherpa-onnx team on 10,000 hours of English).
There's **nothing to train**: we give it the wake word as text, it splits the
word into sounds (`homeboy` → `▁HOME B O Y`) and listens for those sounds.
So any English word works: change `WAKE_SPELLINGS` in `config.py` and restart.
It listens for "homeboy" and "home boy".

The model downloads once, on first start, into your data folder (`wakeword-model`).
It uses about 3% of one CPU core.

**What the test showed (20 Dec 2026):** six computer voices (Indian, US, UK and
Australian English) said 4 phrases with "homeboy", and 9 sentences that only
sound close ("the boy went home", "homework is done", a long news sentence
about homes).

| `WAKE_THRESHOLD` | Heard "homeboy" | Woke up by mistake |
|---|---|---|
| 0.15 or 0.25 (we use 0.25) | 24/24 | 0/54 |
| 0.35 | 20 to 22/24 | 0/54 |

Computer voices are clean. Your own voice, a fan or the TV will be harder, so
the real test is yours: `uv run python -m homeboy.wakeword` prints each time it
hears the word. If it misses you, lower `WAKE_THRESHOLD`; if it wakes by
mistake, raise it.

**Saying it in one breath.** After the wake word, the detector keeps recording
from the same mic until you've been quiet for 0.8 seconds (or 5 seconds if you
never start). A voice detector (the same one barge-in uses) tells talking from
room noise. That recording becomes the question.

One surprise from testing: the detector notices "homeboy" a moment late, when
the next word has already started. So we also keep the last 0.4 seconds before
that moment:

| Kept from before | What Google heard (9 recordings) |
|---|---|
| nothing | "time is it", and 3 came back empty: the first word was cut off |
| 0.2 or 0.4 seconds (we use 0.4) | 9/9 exactly right ("what time is it") |
| 1.5 seconds | "homeboy" came back as "**Mumbai** what time is it" for one voice |

With 0.4 seconds, `uv run python -m evals.wake_word` gets 18/18 questions exactly
right: in one breath, with a pause after "homeboy", and with nothing after it.

---

## 4. Interrupting the agent

You can cut the agent off while it's talking. When that happens:

1. The sound stops at once. The player only plays tiny 10 ms pieces and
   checks for "stop" between them.
2. The LLM is told to stop writing the rest of the answer.
3. Anything that was waiting to be said is thrown away.
4. Only the sentences you actually heard are saved in the conversation, plus a
   note: "the user interrupted me here". So the LLM knows where you cut it off.
5. The agent answers what you said while interrupting.

**How you interrupt:** just start talking while the agent answers. Pressing any
key in its terminal window also works, as a backup.

**How it works inside (`speaker.py` and `barge_in.py`):**

- The player plays **and** records in the same loop, 10 ms at a time, at 16,000
  samples per second. So it always knows which bit of its own voice the mic
  was hearing at each moment. When there's nothing to say, it plays silence,
  so the two stay in step.
- Every 10 ms of mic sound goes through the echo filter, then through the
  three checks from section 5 (sounds like speech, clearly louder than the
  room, for 200 ms in a row).
- While the agent is quiet, it keeps measuring the room's background noise,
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

## 5. How the agent ignores its own voice

### The problem

When the agent talks through your laptop speakers, the microphone hears it too.
If the agent listened for "someone is talking" while it talks, it would hear
itself and keep interrupting itself.

### How ChatGPT and Claude's voice modes solve it

They use **acoustic echo cancellation (AEC)**, the same thing Zoom and Google
Meet use. The idea is simple:

> The agent knows exactly what sound it is sending to the speakers.
> So it can predict how that sound will arrive at the microphone,
> and subtract it. What's left is mostly *your* voice.

```
   what the agent plays ──────────────────────────┐ (the "reference")
          │                                      ▼
          ▼                              ┌────────────────┐
      speakers ─► room ─► microphone ──► │ echo canceller │ ──► mostly your voice
                           (hears you    └────────────────┘
                            + the agent)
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
| Echo removed first | The agent's own voice is mostly gone |
| Voice detector says "speech" (chance > 50%) | It sounds like a person talking, not a fan or a door |
| At least 10 dB louder than the room's background noise | You are close to the mic. The leftover echo is as quiet as the room |

### What the test showed (13 Dec 2026, laptop speakers, nobody talking)

| | Result |
|---|---|
| Delay before the agent's voice reaches the mic | about 190 ms |
| How loud the echo was | about 14 dB above the room noise (fairly weak) |
| After echo cancellation | down to the room noise level |
| Times it would interrupt itself, **without** echo cancellation | 1 to 6 times in 8 seconds |
| Times it would interrupt itself, **with** echo cancellation + the three checks | **0** |

Still to test: your own voice talking over the agent, and loud speaker volume.
Run `uv run python -m experiments.echo_test` for that.

### Backup plan

On very loud speakers, Bluetooth speakers or echoey rooms, some echo can get
through. The backup: saying the wake word "homeboy" always interrupts.
The agent never says its own name, so its own echo can't trigger it. This needs
the offline wake word model, which now exists, but listening for it *while
The agent talks* isn't built yet.

---

## 6. Tools: how the agent does things

### What you can say

| Kind | For example | What happens |
|---|---|---|
| Timers and reminders | "set a timer for 5 minutes", "remind me in 20 minutes to drink water", "remind me tomorrow at 9 am to pay the bill", "remind me at 7 in the evening to walk", "wake me up at 7", "what timers do I have", "cancel my timer" | Beeps and speaks when it's time, even while asleep. If you don't say when, it asks, and a short answer like "10 minutes" or "5 pm" is enough |
| Open apps | "open Spotify", "launch VS Code", "open the calculator" | Any app from your Start Menu |
| Open websites | "open YouTube", "go to gmail", "open github.com" | Opens in your browser |
| YouTube | "play lofi beats on YouTube", "play Arijit Singh songs" | Opens the first video. Without "on YouTube" it asks first |
| Media | "pause", "next song", "previous song", "stop the music" | Presses your media keys |
| Volume | "volume up", "louder", "set volume to 40", "mute", "unmute" | Changes the Windows volume |
| PC info | "how much battery is left", "what time is it", "what's the date" | Answers instantly |
| Weather | "will it rain tomorrow", "weather in Pune", "do I need an umbrella" | Open-Meteo. No city said = Ahmedabad (`HOME_CITY`) |
| Web search | "search for ...", "google ...", "look up ...", "latest news about ...", "who won ...", "price of ..." | DuckDuckGo search, summed up by the LLM |
| Memory | "remember that my sister's name is Priya", "what do you remember about me", "forget my wifi", "forget that", "forget everything" | Kept across restarts. See "Long-term memory" below |
| Chats | "new chat", "do you know about the project we were working on", "what did we talk about yesterday", "continue where we left off" | Finds an old chat and goes on with it. See "Chats" below |

### How it decides: rules first, then the LLM (asking you)

1. `router.py` holds simple rules (patterns of words). The first matching rule
   picks the tool: instant and certain.
2. If nothing matches, the LLM gets your question **with the tools attached**
   (LangChain `@tool`, `LLM_TOOLS` in `tools/__init__.py`). In one go it either
   answers, which is spoken as usual, or picks a tool.
3. A tool the LLM picked is **never done straight away**. The agent says the exact
   action and asks: "Want me to… Play lofi on YouTube?" Only a clear yes runs it.
   If you say no, it just answers your question instead.

This is the hybrid design production voice assistants use: rules for the common
commands (fast, predictable), an LLM for the leftovers, and a person approving
anything the LLM decides. The approval check is plain code, outside the LLM, so
the LLM can't skip it.

Why not let the LLM pick the tool? We tested it on 16 Dec 2026. `qwen2.5:1.5b`
picked the right tool for 8 of 12 questions (twice, with different
instructions), and 16 of 25 in a bigger test. It never called the weather or search tool, and once it made up
an answer instead ("It's 32 degrees in Delhi"). Asking it for a one-word label
was worse (14 out of 25). Small models just aren't reliable at choosing tools.

This "rules first, LLM for everything else" design is also what Home Assistant
(the biggest open-source voice assistant) does by default.

| | Rules (what we use) | LLM picking tools |
|---|---|---|
| Speed | Instant | Seconds |
| Same words, same result? | Always | Not always |
| Understands new wordings | Only the ones we wrote rules for | Yes, if the model is good |
| Works offline | Yes | Only with a local model |

A missed command isn't dangerous: the LLM picks it up (and asks). A wrong
match is worse, because it would *do* something you didn't ask for. So the
rules are strict on purpose.

**What the LLM is allowed to pick:** apps, YouTube, media keys, volume, battery,
time, date, reminders, weather and search. **Not memory**: memories come only
from what *you* say after "remember" (in our first test, the 3B model "remembered"
a joke and a story it had made up itself).

**Can it act without asking?** Only if you switch on "Do them without asking" on
the Settings page, meant for strong models that score well on
`evals/llm_tool_selection.py`. Risky ones still always ask. With the 3B model,
keep it off. The one exception is looking in your old chats: that never needs a question.

**What the tests showed (20 Dec 2026, `evals/llm_tool_selection.py`, qwen2.5:3b):**
147 phrases that need a tool, and 98 that don't (chat, questions, and the
memory phrases, which are the rules' job).

| Try | Wanted a tool: picked the right one | Just chatting: picked a tool anyway |
|---|---|---|
| 1. All tools, plain instructions | 154/170 (91%) | 40/75 (**53%**): "tell me a joke" → saved the joke as a memory, "how do I forget someone" → forget everything |
| 2. No memory tools; "tools only for actions or live information" | 98/147 (67%): too shy, "pause" and "will it rain tomorrow" got no tool | 9/98 (9%) |
| 3. The general rule plus 6 short examples (none from the test set), less randomness | **113/147 (77%)** | **10/98 (10%)**. 4 of these start with "remember…", which the rules catch first, so about 6% in real use |

What's left after try 3:
- Mostly "no tool" when one was wanted (26 phrases: "resume", "what's the price of
  bitcoin"). Harmless: the LLM answers instead.
- A few wrong choices: "louder" → volume 100%, "how warm will it be tomorrow" →
  weather in **London**. Harmless too, because the agent asks first
  ("Set the volume to 100?") and you say no.
- One real bug the test found and we fixed: the LLM sometimes said "cancel my
  timer" without saying how many, and the tool's default is *all*. That now
  counts as risky and always asks.

Remember these are phrases the rules already handle. The LLM only sees what
they miss, so in real use these numbers describe the backup, not the main path.
A stronger model would do much better: GLM-5.3 (OpenRouter, free) picked the
right tool for 18 of a 20-phrase sample on try 1.

Free OpenRouter models aren't reliable enough for a voice assistant: Gemma 4
31B refused 19 of 20 requests (rate limits) on the same day.

### Safety: how a mistake is kept small

How careful to be depends on how bad a mistake would be:

| Risk | Example | What the agent does |
|---|---|---|
| Low, easy to undo | open an app, volume, timer | Does it and **says what it did** ("Opening Spotify."), so you notice a mistake |
| Unsure match | "play it cool" (a video? or just a phrase?), "open visual studio" (you have two) | **Asks first**: "Play it cool on YouTube?", "Open Visual Studio 2022?" If you say no, the LLM answers instead |
| Picked by the LLM | "put some lofi on" (no rule for that wording) | **Asks first**: "Play lofi on YouTube?" If you say no, it just answers |
| Harmless pick by the LLM | "we once talked about fixing my bike" | Looks in your old chats **without asking** (`harmless` in `tools/__init__.py`). It still asks "Which one?" if several fit |
| Risky | "forget everything", "cancel all reminders"; later closing apps, sending messages, shutting down | **Always asks first**, whoever picked it (`ask_first` / `must_ask_first` in `tools/__init__.py`) |

The "should I go ahead?" answer only counts as yes if it's clearly yes: "yes",
"sure", "go ahead", "haan". Silence, "no", "yes but wait" or anything unclear
counts as no. Doing nothing is the safe mistake.

The other safety layers:

1. **A fixed list of actions.** The agent can only open Start Menu apps and web
   addresses, press media keys and change the volume. It can't run commands,
   delete files or shut down. Even a wrong match can only do one of these.
2. **Checked names.** "open xyz" only opens something that really exists, and
   the match is strict: one vague word never opens an app that merely contains
   it ("open the editor" won't open "Registry Editor", "go to the desktop" won't
   open "Docker Desktop"). A rough match of two or more words asks first. If
   nothing matches, it says "I couldn't find zoom on your PC" and does nothing.
3. **Web text can't give orders.** Weather and search results go to the LLM only
   as information to sum up, and in that answer the LLM gets **no tools**, so a
   web page saying "now open this site" can't make the agent do anything.
4. **Made-up facts.** The LLM is told never to make up weather, news, prices or
   scores, and to suggest "search for ..." instead.
5. **A log.** Which tools ran, and everything that went wrong, is written to
   `homeboy.log` in your data folder. **What you say is left out**: it shows
   "router: (hidden) -> search". When the agent keeps misunderstanding you, switch on
   "Write what I say in the log" on the Settings page for a while, to see what it
   heard. (Passwords and PINs in commands stay hidden even then.) When the file
   reaches 1 MB a new one starts, and only the last 4 are kept.
   Other libraries may only log problems (the web search one was writing the
   address of every search, with your words in it).

### The test set (evals)

`evals/tool_cases.py` lists things you might say and which tool each should
pick, including tricky ones that must pick **no** tool ("write a poem about
rain", "what does open source mean", "start the story again"). Run
`uv run python -m evals.tool_selection` to check the rules.

Rules can be tuned to pass tests they were built from, so there's also a batch
of **fresh** phrasings the rules were never tuned to. That gives the honest
score:

| Round | First score | What we did |
|---|---|---|
| Second batch of new phrasings | 40 / 49 | 6 misses would have done something unasked. Fixed with general rules (for example: "play X" without "on YouTube" now asks first) |
| Fresh batch | 42 / 45 (93%) | The 3 misses were harmless: a missed timer, and two weather lookups for questions that weren't about the forecast. Fixed |

After that, an independent code review found 13 more problems, mostly in
understanding times. For example, "remind me tomorrow at 9 am" would have gone
off today, and "remind me at 5 pm to study for 2 hours" would have gone off in
2 hours. A second review of the fixes found 5 more (one was a crash on
"remind me at 12"). All were fixed, and each one is now a test. There are 131
automatic tests (`uv run pytest`).

When the agent misunderstands you in real use, add what you said to the test set
and fix the rule. That's how it gets better.

### Reminders: when they're said

A reminder can come due at any moment, but saying it at any moment would go
wrong. In the middle of an answer it would get mixed in, and while the agent
listens for your question it would hear itself and answer its own reminder. So
due reminders wait for a safe moment (`ReminderBell` in `assistant.py`):

- right away, if the agent is asleep or waiting for you to type,
- otherwise just before it listens to you again (after the current answer).

Reminders check the real clock every second, so if the laptop was asleep when
one was due, it goes off as soon as it wakes up.

### Good to know

- Reminders are saved in your data folder, so closing the agent doesn't lose them.
  Any that came due while it was closed are announced when it starts again:
  "While I was off, you missed your timer for 5 minutes at 3:10 PM". They can be
  up to 30 days ahead ("remind me in 2 weeks to ..." works).
- "cancel my timer" cancels the newest timer only. "cancel all reminders"
  cancels everything. The agent says how many are left.
- "pause" and "play" press the same play/pause key, like your keyboard does.
  Saying "pause" when nothing is playing will start it. "stop the music"
  presses the real stop key.
- Web search tries a few search engines in turn, because any one of them
  sometimes returns nothing.
- Add your own app nicknames and websites in `config.py` (`APP_NICKNAMES`,
  `WEBSITES`).

---

## 7. Other cases and how they're handled

| Situation | What the agent does |
|---|---|
| You say something without "homeboy" while it sleeps | Ignores it, keeps sleeping |
| Google hears "home boy", "Home-boy" or "homie" | Still counts as the wake word |
| "I went home today" | Not the wake word ("home" alone doesn't count) |
| You go quiet for 15 seconds | Goes back to sleep without saying anything |
| It hears you but can't understand the words | Says "Sorry, didn't catch that." Two misses in a row and it gives up and sleeps |
| You say "bye" or "that's all" | Says goodbye and sleeps |
| A long sentence that contains "bye" ("how do you say bye bye in French") | Treated as a real question, not a goodbye. Goodbyes are 5 words or fewer |
| The LLM answers with markdown (`**bold**`, `# headings`, links) | Symbols are removed before speaking, so it doesn't read out "asterisk" |
| The brain doesn't answer | Says what's wrong and what to do: see "When the brain has a problem" below |
| The LLM returns an empty answer | Says "Hmm, I've got nothing on that one." |
| No internet for the voice | Prints an error and stays silent for that sentence |
| Mic unplugged or any other error | Prints the error, waits 2 seconds, keeps running |
| Ctrl+C, or Quit in the tray menu | Quits cleanly |
| You start a second the agent | It says one is already running, and stops |

### When the brain has a problem

Providers answer with a status number when something's wrong. `errors.py` turns it
into one sentence, said out loud and shown as a Windows notification (so you also
see it without internet, when the agent can't talk).

| What happened | What the agent says (shortened) |
|---|---|
| 401, wrong key | "Groq didn't accept your key. Check it on the Settings page." |
| 402, no money left (OpenAI sends 429 for this, Anthropic 400) | "Your OpenRouter account is out of credit..." |
| 403, key not allowed | "Your OpenAI key isn't allowed to use this model..." |
| 404, unknown model (OpenRouter sends 400) | "OpenRouter doesn't have the model ... any more. Pick another one..." |
| 429, too many questions | "Wait a minute and try again", or "You've reached today's limit" |
| 500 and up | "Anthropic is having problems right now. Try again in a minute." |
| No key saved | "Your Groq key is missing. Add it on the Settings page." |
| Can't connect | "I can't reach OpenAI. Is the internet working?" |
| Ollama isn't running | "I can't reach Ollama, my brain on this PC. Start Ollama and try again." |
| Ollama model not downloaded | "The model ... isn't downloaded... or run: ollama pull ..." |
| Not enough memory for the model | "There isn't enough free memory for ... Close some apps, or pick a smaller model." |

This works the same for OpenAI (ChatGPT), Anthropic (Claude), Groq, OpenRouter and
Ollama. Wrong keys (all four online ones), and OpenRouter's no credit and unknown model,
were tried for real. The others need a paid account to see for real, so we sent our real
connections to a fake server that answers the way each provider is expected to. The full
technical error is always in `homeboy.log`.

Some models can only chat and refuse questions that come with tools. The agent
notices, and asks again without tools.

### Which clock it uses

Your PC's own clock and time zone, everywhere (reminders, "what time is it", the date
the LLM is told). Nothing is in UTC. Weather for another city uses that city's date.
Reminders are saved as clock times, so if you change the PC's time zone, "at 5 PM"
still means 5 PM on the new clock.

### A crash we found and fixed

The agent used to crash at startup every time. Two parts were starting the
audio system at the same moment, from different threads: the speaker and the
mic calibration. The audio system (PortAudio) can't handle that. The fix: the
speaker opens its sound device at the very start, on the main thread, before
its helpers start. Since step 4 the speaker keeps the mic open all the time
too, and Google's listening opens it a second time; Windows allows that.

### Chats (short-term memory)

Every chat is saved, so it survives a restart (`chats.py`). A chat is a **thread**:
questions and answers that belong together. You never manage them by voice.

| When | What happens |
|---|---|
| 30 quiet minutes, or you say "new chat" | The next question starts a new chat. It starts empty: old chats are only searched when you refer to one |
| You restart the agent within those 30 minutes | It goes on where you were |
| "do you know about the project we were working on" | The agent finds that chat and goes on with it. If several fit, it asks: "I found 2: Goa trip plan, on Tuesday; and the agent wake word, yesterday. Which one?" |
| "what did we decide about the wake word", "which laptop did you suggest me last time" | It answers from that chat, but **you stay in the one you're in**. What it found is kept for your next questions ("and how much was it?") until this chat ends or the agent restarts |
| "which hotel did you suggest last time" | "Last time", "earlier" or "a few days ago" can be this chat or an old one. It looks in this chat first (also in parts the LLM no longer sees), then in old ones. If both fit, it asks: "In this chat, or in Goa trip plan, on Tuesday?" A clear day ("yesterday") searches only that day |
| Nothing fits | "I couldn't find a chat about quantum physics." It doesn't make something up |

**What you see and what the LLM gets are kept apart.** A long chat doesn't fit in the LLM's
memory (its **context window**), so the older half becomes short notes. The messages themselves
are never changed or deleted by that:

| | Contains |
|---|---|
| You, on the History page | Every message, exactly as it was said |
| The LLM | Notes about the older part ("- Rahul has a peanut allergy."), then the newer part word for word |

**How long is too long?** That depends on the model, so the agent looks up how much it can read
(its *context window*, `context_window` in `llm.py`) and counts in tokens (about 4 letters each),
not in messages:

```
notes start at = the smaller of: 70% of the model's window, or 32,000 tokens
notes may have = 10% of that, at least 150 and at most 800 words
```

| Model | Window | Notes start at | Notes may have |
|---|---|---|---|
| qwen2.5:3b in Ollama | 4,096 | 2,867 tokens | 215 words |
| A model that reads 128,000 | 128,000 | 32,000 tokens | 800 words |
| A model that reads 1,000,000 | 1,000,000 | 32,000 tokens | 800 words |

Both 32,000 and 800 can be changed on the Settings page ("Long chats"). The instructions and the
list of tools count too: on qwen2.5:3b they take about 1,150 tokens, which leaves room for about
20 to 30 short voice messages word for word.

**Why these numbers** (decided 26 Dec 2026):

| Decision | Why |
|---|---|
| Use the model's own window, not a number of messages | Models differ a lot: 4,096 to over a million tokens. A fixed "20 messages" was much too little for big models and could still be too much for a small one. Cursor, Gemini CLI and Codex also go by the model's window |
| 70% of it | Room is needed for the answer and for the notes themselves. Others pick between 50% ([Gemini CLI](https://raw.githubusercontent.com/google-gemini/gemini-cli/main/packages/core/src/context/chatCompressionService.ts)) and about 90% (Codex) |
| But never more than 32,000 | The whole chat is sent with every question, so a longer one is slower and, online, costs more each time: about 13 cents a question at 32,000 tokens with Claude Opus 5.5, about $4 at a million. And [models get less reliable with very long texts](https://research.trychroma.com/context-rot), even within their window. OpenAI calls [20,000 to 32,000 typical for voice apps](https://developers.openai.com/cookbook/examples/context_summarization_with_realtime_api). Coding tools use much more ([Claude: 150,000](https://platform.claude.com/docs/en/build-with-claude/compaction.md)), but they work with big files |
| Keep the newer half word for word | Gemini CLI keeps the newest 30%, LangChain the newest 20 messages. The newest part matters most, and it doesn't have to go through the LLM |
| Notes get 10%, at most 800 words | Without a size, notes grow with the chat, since the LLM tries to keep every fact. When they're too long, the next round tells the LLM to shorten them (`TOO_LONG`): leave out what's finished or no longer true. Longer notes would mostly keep old details, and those can be found anyway ("what did you say earlier about...", "which hotel did you suggest last time") |
| One short paragraph | It reads well and doesn't push the model into a shape. OpenAI's voice example does the same. We also tried a form with sections ("About:", "Decided:"...), like Gemini CLI and Factory use: with it, the 3B model kept only the last topic of a long chat. See the test below |
| One question to the LLM, not the whole chat | It gets only the notes so far and the older half. That fits in one go, because notes start at 70% and only half is sent. Only a chat that's much too long (you switched to a smaller model) goes in parts, each saved right away. Ollama would otherwise cut off a too-long text without an error |

**What notes look like** (written by qwen2.5:3b in the test):

> The user has an interview at Zoho on Wednesday at 11 for a backend developer job in Python.
> Their friend Karan works there. The user is bad at SQL joins and will prepare two projects to talk about.

**How the notes are made** (`tidy_chats.py`):

1. The LLM gets the notes so far and the older half, without commands like "volume up".
2. It writes the complete new notes as one short paragraph, within their size.
3. Code checks the answer. It leaves out double lines, and any fact with a number nobody said
   (you said "25,000", the notes say "52,000"). Only that fact goes, not the whole line or the
   notes. Times like "6:30" aren't checked, since "half past six" may become "6:30". If the LLM
   copied the chat, or forgot much of the old notes, nothing is saved and it tries again later.
4. It happens while the agent sleeps, or while it listens if the chat gets too long during a talk.
   It stops the moment you ask something.

**What the tests showed (26 Dec 2026, `evals/chat_notes.py`):** three made-up chats with 25 facts,
each with a fact that changes, one that's said twice, and small talk. "Kept" means in the notes, or
still there word for word. Each line is one run, so small differences can be chance.

| Model, notes as | Kept | Wrong | Written twice | All three topics in one chat (`--growth`) |
|---|---|---|---|---|
| qwen2.5:3b, **paragraph** (what we use) | 23 of 25 | 0 | 1 | **20 of 25**, notes grew to 194 words (room for 150) |
| qwen2.5:3b, form with sections | 21 of 25 | 1 | 2 | **5 of 25**: only the last topic was left |
| nemotron-3.5-lightning (free, online), paragraph | 25 of 25 | 0 * | 1 | not finished (free models are slow and limited) |

\* The test flagged 2, but both were right: "moved from Monday", and Dev paying 7,000 *of* 18,000.

Before 25 Dec, the 3B model mostly copied the chat instead of writing notes. In a chat of 222
messages it now kept 11 of 12 facts, but still said "rent a scooter" after that changed to taxis.

**Looking back in a long chat.** Notes always leave out some detail; that's the trade-off every
tool makes for speed, cost and a model that stays reliable. What they leave out isn't gone: every
message is saved. So the LLM has a tool, `chat_find`, to look up something said before that it
can't see now:

1. It searches the older part of this chat first: by words, and by meaning with the embedding model
   (`embeddinggemma`). It gives the LLM the 3 best questions, each with its answer, if they're alike
   enough (`MAYBE`, 0.25: unrelated text scores about 0.13 with this model, related about 0.39).
2. If nothing fits, it looks in older chats.
3. The LLM is told that it only has notes about the older part, and can look things up.

The LLM decides when, like in Cursor (it can search the whole history), Letta/MemGPT (its
`conversation_search`) and Claude. The agent doesn't search before every question: most questions
don't need it, and a model that can use tools knows when it does. It's harmless, so it never asks
first. The fixed phrases ("what did you say earlier about...") still search right away, with any
model. A search takes 6 ms by words; with meaning about 115 ms, or about 4 s if the embedding
model has to be loaded again.

**How well it works** (26 Dec 2026, `evals/look_back.py`): a chat of 72 messages, the older 48 only
as notes. Questions whose answer is only in the older part ("what camera do I use?"), questions
the notes or newer messages answer, and small talk:

| Model | Needs a look back: right | Looked back when not needed | The rest: right |
|---|---|---|---|
| nemotron-3.5-lightning (OpenRouter, free) | **4 of 6** | **0 of 7** | 7 of 7 |
| qwen2.5:3b (on this PC) | 0 of 6 (never looked back) | 0 of 7 | 5 of 7 |

Nemotron missed two: it asked "which camera?", and looked the salary up on the web instead.
qwen2.5:3b never used the tool, and also missed two answers that were in the newer messages it
had (we checked they were sent). Hugging Face models weren't tested yet: they need a card on the
account first. The fixed phrase ("I told you about my camera before") worked on qwen2.5:3b;
Nemotron had reached OpenRouter's daily limit by then. Picking a better main model is next.

What we tried and didn't keep: comparing facts by meaning to remove double ones ("Rahul can't eat
peanuts" and "*Priya* can't eat peanuts" score the same as a real repeat), and one fact per topic
or person (the 3B model then mixed up people and overwrote facts, which is worse than a repeat).
For later, with a stronger model: a second question that checks the notes, like Gemini CLI does.
The 3B model found nothing wrong when we tried it.

- Titles are made by the LLM too, while the agent sleeps.
- **Hybrid search** (`chat_search.py`): by words ("wake word", names) and by meaning
  ("that holiday thing" finds "Goa trip") together. While the agent sleeps, a small local embedding model
  (`embeddinggemma`) turns each question with its answer into 768 numbers. Texts that mean
  about the same get about the same numbers, and pgvector finds the nearest ones with an HNSW index.
- Something always comes out nearest, even if nothing fits. So the agent is sure (it opens the chat),
  not sure ("I'm not sure. Do you mean Goa trip plan, on Tuesday?"), or finds nothing that fits.
  Then it says so and names the closest three: "Is it one of those?"
- Without the embedding model the search goes on by words. The texts never leave the PC for this.
- Old chats go to the LLM as information, with no tools attached: the messages that fit the
  question best, the last six, and the notes if there are any (only long chats have them).
- We don't use LangGraph's checkpointer: two small tables do the same job more simply.
  It makes sense once the agent does tasks of several steps.

**The History page** (tray menu, or `uv run streamlit run app.py`, then "history")
shows what the agent heard, which tool it used and what it answered. Tick "the agent
misunderstood this" on the bad ones: they're the best new test cases. You can search,
delete one chat or all, choose how long chats are kept (90 days at first), or switch
saving off. Anything that looks like a password or PIN is hidden.

**Voice and browser share the same chats.** Start one by voice and go on typing on the chat
page (`app.py`), or the other way round: each one reads what the other added, and goes on
with whichever chat you used last. The chat page only talks: it can't set timers or open apps.

**How good is the search?** `evals/chat_search.py`: 30 chats, some alike on purpose. None of
these questions were used to set the limits. "Vague" means one or two words, like "pet" or
"money"; they were added after "that holiday thing" failed in a real try.

| | 30 normal questions: right away | 20 vague ones: right away | Asked for nothing (both) | Wrong chat opened (both) |
|---|---|---|---|---|
| Words only | 22 | not measured | | |
| Words + `nomic-embed-text` | 26 | 9 | 7 | 3 |
| **Words + `embeddinggemma`** (what we use) | **30** | 11, and the right one offered in 6 more | **0** | 2 |

Letting the 3B LLM suggest related words first ("holiday" → "vacation, travel, cruise") and
searching again brought nothing with the better model, and took 2 to 3 seconds. So we left it out.

**What the other tests showed (25 Dec 2026, qwen2.5:3b):** 15/15 phrases written before the
rules went the right way.
For wordings the rules miss ("we once talked about fixing my bike"), the LLM can pick
the search itself, at any moment in a chat. It doesn't ask first, because looking in your own
chats is harmless. But don't count on the 3B model for this: it did in 2 of 3 in a small try, and
in **0 of 8** in a second one ("which laptop did you suggest me last time"). Mentioning old chats in
its instructions gave 2 of 6, so that wasn't kept. Instead there's a rule for "you suggested / told
me / we talked about" together with "last time / yesterday / a few days ago" (`said_before_rule`):
9 of 9 phrases written before the rule went to the search, and none of the 8 others did. With this
extra tool it
picked a tool while just chatting in 12 of 96 phrases (10 of 98 before; only one of the 12
was the new tool).

### Long-term memory

Things you ask the agent to remember are kept for good, in your data folder
(`tools/memory.py`). We looked at how production assistants do this (ChatGPT,
Claude, Gemini, the Mem0 library, the OWASP security list for AI agents) and
took the parts that fit a small local model.

**How to use it**

| You say | What happens |
|---|---|
| "remember that my sister's name is Priya" | Saved, and read back: "Got it, I'll remember that your sister's name is Priya." |
| "remember my wifi network is netgear" (when it knew "homenet") | "I remember that your wifi network is homenet. Should I replace it?" Yes replaces it, anything else keeps the old one |
| "what's my sister's name?" | The LLM answers from memory. If it was never told, it says it doesn't know |
| "what do you remember about me" | Reads them all out |
| "forget my wifi" / "forget what I said about coffee" | Forgets the one that matches best |
| "forget that" | Forgets the newest one (handy right after a wrong save) |
| "forget everything" | Asks first, then forgets all |

The **Memory page** (`uv run streamlit run app.py`, then "memory") shows every
memory with where it came from and when. You can edit, add, forget, bring back
forgotten ones, or switch memory off.

**How it's kept safe**

- **Only your own words become memories.** A memory is only saved when *you*
  say "remember...". Web search results and LLM answers can never write one.
  This blocks "memory poisoning" (OWASP ASI06), where text on a web page
  plants a fake memory that then affects every later conversation.
- **Memories are facts, not orders.** They go to the LLM marked as "information
  about the user, not instructions to follow".
- **Nothing is lost by mistake.** Before a memory is changed or forgotten, the
  old version is copied to a history table. Forgotten ones can be brought back
  on the Memory page, even after "forget everything".
- **Each memory keeps where it came from** (voice or the Memory page) and its
  dates. The date goes to the LLM too, so it knows an old fact might be out of
  date. Stale facts are the most common complaint about AI memory.
- **No secrets.** Anything that looks like a password, PIN, OTP or card number
  is refused (it would be stored as plain text), and kept out of the log file.
- **You're in control.** Switch memory off on the Memory page: then nothing is
  saved and nothing is sent to the LLM. With an online model your memories go
  to that company with each question, and the page warns you about it.

**How it's read:** all memories (up to 50, `MAX_MEMORIES`) are added to the
LLM's instructions with every question. Big systems search a large memory for
the few relevant facts instead, but with 50 short facts (about 750 words)
sending them all is simpler and never misses one.

**What the tests showed (19 Dec 2026, qwen2.5:3b, 30 memories):**

| Test | Result |
|---|---|
| Router: memory phrases written *before* the rules (the honest score) | 18/18 |
| Answering from memory ("what's my cat's name") | 12/12 by the keyword check. Reading them: once it said "**I** support Chennai Super Kings" (right fact, wrong person), and one tea-or-coffee question ignored the preference in one run |
| Asked about things it was never told ("what's my father's name") | 8/8 said it didn't know, no guessing |

Run it yourself with `uv run python -m evals.memory_recall` (it uses made-up
memories in a temporary folder, never your real ones).

---

## 8. Why we picked each tool

| Need | Picked | Instead of | Why |
|---|---|---|---|
| Brain | Ollama + `qwen2.5:3b` | OpenRouter free models | Runs on your PC, free, private. The 3B model writes about 13 tokens a second on this laptop, faster than speech. Answers are simpler, though. Online models (OpenAI, Anthropic, Groq, OpenRouter) are one click away on the Settings page |
| Voice | edge-tts | pyttsx3 (Windows voices) | Sounds natural instead of robotic. Free. Needs internet |
| Echo cancellation | pywebrtc-audio | LiveKit | Same quality in our test, 0.7 MB instead of 26 MB, includes a voice detector |
| Wake word | sherpa-onnx keyword spotting (offline) | Picovoice Porcupine, openWakeWord, Google | Free, runs on your PC, any word works without training. Picovoice ended its free plan on 30 June 2026; openWakeWord is no longer maintained. Google (the old way) sent everything it heard online. Google stays as the fallback |
| Choosing tools | Our own rules | Letting the LLM choose | Qwen 1.5B chose right for only 8 of 12, and 16 of 25 (section 6) |
| Weather | Open-Meteo | Weather sites needing a key | Free, no key, no sign-up |
| Web search | ddgs (DuckDuckGo search) | Paid search APIs | Free, no key. Falls back to other engines if one returns nothing |
| Volume | pycaw | Pressing volume keys | Can set an exact volume and mute properly |

**About "training the homeboy model":** this is not a language model and not a
voice. It's a tiny audio detector (a few hundred KB) that only answers one
question, many times a second: "was the sound *homeboy* just said?" It is
trained for free in a Google Colab notebook from computer-generated voices.

---

## 9. Files and how to run things

```
assistant.py            Start here: sleep → wake → talk loop, and interrupting
app.py                  Browser chat page (Streamlit)
pages/settings.py       Settings page: pick the LLM, save API keys
pages/memory.py         Memory page: see, edit and forget what the agent remembers
pages/history.py        History page: your chats, as they were said
homeboy/
    config.py           ALL settings: wake word, voice, speed, LLM providers, timeouts, prompt
    storage.py          The database connection, settings, API keys
    tables.sql          All tables of the PostgreSQL database
    setup_database.py   Makes the database, once
    chat_search.py      Finds old chats by words and meaning
    sandbox.py          Temporary data for tests and evals, so they never touch yours
    stt.py              Ears: mic → text (Google)
    llm.py              Brain: streams the answer sentence by sentence
    tts.py              Mouth: text → sound (edge-tts)
    speaker.py          Plays sound and hears the mic together, can stop mid-word
    barge_in.py         "Is the user talking over me?" (echo filter + 3 checks)
    interrupt.py        Backup interrupt: a key press
    tray.py             The face next to the clock, and its menu
    icons.py            Draws the face, one short animation per mood
    chats.py            Your chats: saving, finding, and what the LLM gets of them
    tidy_chats.py       Titles, and notes about long chats, made in the background
    errors.py           Turns LLM errors into clear sentences: what's wrong, what to do
    status.py           What the agent is doing now, and whether the mic is muted
    startup.py          Start with Windows, and only one the agent at a time
    phrases.py          "Was that the wake word?" / "goodbye?" / "a clear yes?"
    router.py           "Which tool does the user want?" (rules, no LLM)
    tools/
        apps.py         Open apps, websites, YouTube
        pc.py           Media keys, volume, battery, time, date
        reminders.py    Timers and reminders, and understanding times
        old_chats.py    "New chat", and finding an old one ("which one?")
        memory.py       Long-term memory: remember, forget, and what the LLM is told
        weather.py      Weather (Open-Meteo)
        search.py       Web search (DuckDuckGo)
        base.py         Shared bits: results, logging, pretend mode
    wakeword.py         Offline wake word: hears "homeboy" on your PC (sherpa-onnx)
evals/
    tool_cases.py       Things you might say, and the tool each should pick
    tool_selection.py   Checks the router against them
    llm_tool_selection.py  Checks how well the LLM picks tools, and how often it asks for nothing
    memory_recall.py    Checks the LLM answers from memory and admits what it doesn't know
    chat_search.py      Checks that the right old chat is found, and nothing when nothing fits
    chat_notes.py       Counts what the notes about a long chat kept, lost, got wrong or repeated
    look_back.py        Checks that the LLM looks up what the notes left out, and only then
    wake_word.py        Checks the wake word is heard, and sound-alikes don't wake it
tests/                  Automatic tests (run with: uv run pytest)
experiments/
    echo_test.py        Tests the echo cancellation with your speakers
docs/
    HOW_IT_WORKS.md     This file
```

| To... | Run |
|---|---|
| Start the voice assistant (Ollama must be running) | `uv run assistant.py` |
| Same, but type instead of talking | `uv run assistant.py --type` |
| Check the tool router | `uv run python -m evals.tool_selection` |
| Set up the database, once | `uv run python -m homeboy.setup_database` |
| Check finding old chats | `uv run python -m evals.chat_search` |
| Check the notes about long chats | `uv run python -m evals.chat_notes` (add a provider and model to try another one) |
| Check looking back in a long chat | `uv run python -m evals.look_back` (the same) |
| Check the LLM picking tools | `uv run python -m evals.llm_tool_selection` (add `--chat` for chat phrases only) |
| Check answers from memory (Ollama must be running) | `uv run python -m evals.memory_recall` |
| Check the wake word (computer voices) | `uv run python -m evals.wake_word` |
| Test the wake word with your own voice | `uv run python -m homeboy.wakeword` |
| Run all automatic tests | `uv run pytest` |
| Open the chat page and the Settings page | `uv run streamlit run app.py` |
| Test the mic | `uv run python -m homeboy.stt` |
| Test the voice | `uv run python -m homeboy.tts` |
| Test stopping speech | `uv run python -m homeboy.speaker` |
| Test the brain | `uv run python -m homeboy.llm` |
| Test echo cancellation | `uv run python -m experiments.echo_test` |

Want to change how the agent behaves (voice, speed, timeouts, what it says, home city, app nicknames)?
Everything is in `homeboy/config.py`. The LLM can also be picked on the Settings page.

---

## 10. Progress

| Step | What | Status |
|---|---|---|
| 1 | Local brain (Ollama) + streaming answers | Done |
| 2 | Natural voice + speech you can stop (key press) | Done |
| 3 | Echo cancellation test | Done on my side; your voice test still to do |
| 4 | Interrupt by just talking (barge-in) | Built; needs your voice test |
| Tools | Timers, apps, websites, media, volume, weather, search | Built and tested in pretend mode; needs your real test |
| Saved reminders | Reminders survive a restart; missed ones are announced | Built and tested |
| Settings | Settings page: pick any Ollama or online model (OpenAI, Anthropic, Groq, OpenRouter); data kept in your own folder | Built and tested; Anthropic, OpenAI and Groq not tried with real keys yet |
| Long-term memory | "remember that...", forget, Memory page, history you can undo | Built and tested; needs your voice test |
| 5 | Offline "homeboy" wake word (sherpa-onnx keyword spotting), and "homeboy, what time is it" in one breath | Built; 24/24 heard, 0/54 false wakes, 18/18 questions exactly right with computer voices; needs your voice test |

### What's next, in order

| # | Step | Why |
|---|---|---|
| 6 | ~~Speech to text on your PC~~ | **Measured, not switched (20 Dec 2026).** Google stays: see "Speech to text: Google or on your PC?" below |
| 7 | ~~Start with Windows, plus a tray icon~~ | **Done (25 Dec 2026)**: see "The face next to the clock" in section 2 |
| 8 | ~~Small fixes~~ | **Done (25 Dec 2026)**: "in 2 hours" instead of "1 hour and 59 minutes and 52 seconds", your words stay out of the log, clear error messages, new models without a restart |
| 9 | **The agent's voice made on your PC**, optional | Today Microsoft's online service (edge-tts) turns every answer into sound, so without internet the agent can't talk. Piper and Kokoro are two free programs that make the voice on your PC instead (Piper: small and fast; Kokoro: sounds more natural, heavier). Not tried yet; only if it sounds good enough |
| 10 | **Multi-step tasks** ("find a pasta recipe and set a timer for it"): the LLM plans several tool calls in a row, like an agent. Probably with LangChain's agent loop and its built-in approval step (`HumanInTheLoopMiddleware`) | Needs a stronger model, and a design talk first |
| 11 | **The rest of the memory list** (below) | Most need a stronger model or more memories first |
| 12 | **A body**: an animated character that walks around the screen and talks | Last of all |

### Known issues

Things we know about and decided to leave for now:

| Issue | What happens | Possible fix |
|---|---|---|
| **Looking back depends on the model** | In a long chat the LLM decides when to look up a detail the notes left out (see "Looking back in a long chat"). A model that rarely uses tools (qwen2.5:3b) may answer from the notes, say it doesn't know, or guess. The fixed phrases ("what did you say earlier about...") search with any model | Use a model that scores well on `evals/look_back.py` |
| **The first look back after a quiet minute is slower** | The embedding model leaves memory after a minute; loading it again takes about 4 s | Load it when you say "homeboy", while you're still talking. It needs about 690 MB of memory, which is tight next to the 3B model on this PC |
| **The number check can remove a correct fact** | The LLM works out "11,000 left" from 18,000 and 7,000. Nobody said 11,000, so that fact is left out of the notes. (Times like "6:30" are already let through.) | Count how often it happens (`evals/chat_notes.py` shows them), then decide |
| **A wrong time or word isn't caught** | The number check doesn't check times, or words ("the train is faster") | A second question that checks the notes, with a stronger model (see above) |
| **Notes can still lose older topics, and grow past their size** | When three topics were in one long chat, qwen2.5:3b's notes lost 5 of 25 facts. In a chat of 60 questions (`--growth --long`) they grew to 237 words with room for 150: it ignored the request to shorten them. Lost details can still be looked up (above) | A model that follows the size better; if needed, code that cuts the oldest sentences when notes stay too long |
| **A changed fact can stay** | In a test chat of 222 messages, the notes still said "rent a scooter" after it changed to taxis | Better with stronger models; the eval counts it |
| **Window not tried with real OpenAI, Anthropic or Groq keys** | Looking up their window is tested with made-up answers only | Try it when a key is there |

### Speech to text: Google or on your PC?

We tested four free models that run on your PC (sherpa-onnx) against Google, on
15 phrases for the agent, said by 6 computer voices (Indian, US, UK, Australian English).
The real question isn't "how many words are wrong", it's **"does the agent still
do the right thing?"**, so each text went through the router and was compared
with the true sentence (for reminders: the same time and message).

| Model | Right command (of 90) | Time per phrase | Extra RAM | Main mistakes |
|---|---|---|---|---|
| **Google** (online, what we use) | **87** | 0.77 s | none | Only the wake word ("Mumbai", "tomboy"), which our 0.4 s cut already keeps out in real use |
| Moonshine base | 78 | 0.10 s | 208 MB | Indian names and places: "Arijit Singh" → "Rigit Sing", "Ahmedabad" → "a metabod" |
| Moonshine tiny | 74 | 0.06 s | 104 MB | The same, more often |
| Kroko (streaming) | 71 | 0.16 s | 167 MB | Writes "five thirty PM", which our reminder parser doesn't read yet |
| Parakeet 110M | (more word errors than the rest, not checked further) | 0.12 s | 207 MB | |

**Decision: keep Google for now.** It's clearly more accurate on Indian names and
places (a weather question for your own city failing is a dealbreaker), and the
wake word problem it had is already handled by keeping only 0.4 s before the
wake word. Local models are about 8 times faster and work offline, so ideas for later:
- Moonshine base as an **offline fallback**, when there's no internet.
- **Hotwords** (the streaming model can boost chosen words like "Ahmedabad",
  your app names and contacts), which might close the Indian-names gap.
- Re-test with **your own voice**: computer voices are only a first check.

All along: your own tests with your voice (echo, barge-in, tools, memory, wake
word, the Settings page with real keys). Every mistake you find becomes a test
case.

### Later, for memory

Things big systems do that we left for later, and why:

| Later | Why not now |
|---|---|
| **Redaction**: hide secrets instead of refusing ("my wifi password is [hidden]"), in memories, the log, and text sent to online LLMs (e.g. Microsoft Presidio finds personal data) | Refusing is simpler and safe for now. Needed once the agent picks memories itself |
| **Suggested memories**: the LLM notices facts in the chat and asks "Want me to remember that?". Like Mem0: each new fact is checked against old ones and becomes add, update, delete or nothing | A 3B model is too unreliable (60% even at picking tools). Needs a stronger model, an eval first, and always your yes |
| **Search instead of sending all**: find the few memories that matter for the question (meaning + keyword search) | Only needed past about 50 memories |
| **Show which memory was used** for an answer, like ChatGPT's "sources" | Nice to have once there are many memories |
| **Private chat**: a mode that doesn't use or save memory, like ChatGPT's temporary chats | Switching memory off covers it for now |
| **Projects**: chats and memories grouped by project, like in ChatGPT | Threads and the search cover the start of it |
