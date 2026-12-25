"""All of Homeboy's settings in one place.

Want to change how Homeboy behaves? Start here.
A few settings can also be changed on the Settings page (uv run streamlit run app.py).
Those are saved in your data folder (see storage.py) and win over the defaults here.
Secret keys are not written here: they are read from .env files.
"""
from dotenv import load_dotenv

from homeboy import storage

# Read the API keys into environment variables: first the project's .env,
# then the one in your data folder (keys saved from the Settings page win).
load_dotenv(override=True)
load_dotenv(storage.keys_file(), override=True)


# ---------- Wake word ----------

WAKE_WORD = "homeboy"

# Google often writes "homeboy" as "home boy", or hears "homie".
# This pattern accepts all of them. (Used only if the offline detector can't start.)
WAKE_WORD_PATTERN = r"\b(home ?boy|homie)\b"

# The offline detector (wakeword.py) listens for these. Any English words work,
# no training needed: change them and restart. Each extra one adds a little
# risk of waking by mistake.
WAKE_SPELLINGS = ["homeboy", "home boy"]

# How sure the detector must be, 0 to 1. Lower wakes more easily (and by
# mistake more often). In our test 0.25 heard 24/24 and woke by mistake 0/54.
WAKE_THRESHOLD = 0.25


# ---------- Chats ----------

# After this many quiet minutes, the next question starts a new chat (a "thread").
NEW_CHAT_AFTER_MINUTES = 30

# Chats are deleted this many days after you last used them. Changed on the History page.
KEEP_CHATS_DAYS = 90


# ---------- Tray icon ----------

# The Settings and Memory pages open at http://127.0.0.1:<this number>.
PAGES_PORT = 8765


# ---------- Conversation ----------

GREETING = "Yo, what's up?"
FAREWELL = "Later! Just say {wake_word} when you need me."
DIDNT_HEAR = "Sorry, didn't catch that."
GIVE_UP = "I'm having trouble hearing you. Wake me up again when you're ready."

# Saying one of these sends Homeboy back to sleep.
SLEEP_PHRASES = [
    "go to sleep", "goodbye", "good bye", "bye", "that's all", "thats all",
    "that is all", "stop listening", "never mind", "nevermind",
]

# Seconds of silence before Homeboy goes back to sleep.
IDLE_TIMEOUT = 15

# How many times in a row Homeboy can fail to understand you before it gives up.
MAX_MISHEARS = 2


# ---------- Speech to text (listening) ----------

# Try "en-IN" if Google has trouble with your accent.
LANGUAGE = "en-US"


# ---------- Text to speech (talking) ----------

# Homeboy uses Microsoft Edge's free online voices (needs internet).
# Some others to try: "en-US-GuyNeural", "en-US-BrianNeural", "en-IN-PrabhatNeural" (Indian English).
VOICE = "en-US-AndrewNeural"

# Talking speed: "+0%" is normal, "+20%" faster, "-10%" slower.
SPEECH_RATE = "+5%"


# ---------- LLM (the brain) ----------

# The LLMs Homeboy can use. Ollama runs on your PC; the others run online and need a key.
# (Hugging Face sends each question to one of several companies that run the model.)
#   url:      where its API is (Anthropic doesn't need one, it has its own library)
#   key_name: the name of its API key in the .env file
# (127.0.0.1 is this PC. Not "localhost": Windows then tries another way first,
# and every new connection took 2 seconds longer.)
PROVIDERS = {
    "ollama": {"label": "Ollama (on your PC, free, private)",
               "url": "http://127.0.0.1:11434/v1", "key_name": ""},
    "openai": {"label": "OpenAI (ChatGPT models)",
               "url": "https://api.openai.com/v1", "key_name": "OPENAI_API_KEY"},
    "anthropic": {"label": "Anthropic (Claude models)",
                  "url": "", "key_name": "ANTHROPIC_API_KEY"},
    "groq": {"label": "Groq (fast, has a free tier)",
             "url": "https://api.groq.com/openai/v1", "key_name": "GROQ_API_KEY"},
    "openrouter": {"label": "OpenRouter (many models, some free)",
                   "url": "https://openrouter.ai/api/v1", "key_name": "OPENROUTER_API_KEY"},
    "huggingface": {"label": "Hugging Face (many open models, cheap)",
                    "url": "https://router.huggingface.co/v1", "key_name": "HF_TOKEN"},
}

# Which LLM to use, and which of its models. Pick them on the Settings page;
# these are the defaults until you do.
LLM_PROVIDER = "ollama"
LLM_MODEL = "qwen2.5:3b"


def provider_name(provider: str) -> str:
    """ "OpenAI (ChatGPT models)" -> "OpenAI" """
    return PROVIDERS[provider]["label"].split(" (")[0]


# Ollama only: how long it keeps the model in memory after the last question.
# Loading it again takes a few extra seconds, but while loaded it uses about 2.2 GB of RAM.
OLLAMA_KEEP_ALIVE = "30m"

# How much an LLM can read at once (its "context window") is counted in tokens, about 4 letters
# each. Every model has its own, and Homeboy looks it up. When a chat (with the instructions)
# fills SUMMARIZE_AT of it, its older half is turned into notes. But never later than at
# MAX_CHAT tokens: the whole chat is sent with every question, so longer is slower and costs
# more online, and models get less reliable with very long texts. Change it on the Settings page.
SUMMARIZE_AT = 0.7
MAX_CHAT = 32000
UNKNOWN_WINDOW = 8000  # for a model that doesn't say how much it can read

# If the notes couldn't be made yet, the oldest messages are left out of the question at
# FULL_AT of the window, or 20% past MAX_CHAT. The rest is for the answer.
FULL_AT = 0.85

# The notes get about this share of the chat's room, but at least NOTES_MIN_WORDS words and at
# most MAX_NOTES_WORDS (Settings page). Longer notes would mostly keep old details that can be
# searched for anyway ("what did you say earlier about...").
NOTES_SHARE = 0.10
NOTES_MIN_WORDS = 150
MAX_NOTES_WORDS = 800

# Instructions for the LLM. {now} is replaced with the current date and time.
SYSTEM_PROMPT = """You are Homeboy, a friendly voice assistant running on the user's Windows PC.
Everything you say is read aloud by a text-to-speech engine, so:
- Keep answers short: one to three sentences unless the user asks for detail.
- Speak in plain conversational sentences. No markdown, lists, code blocks, emojis or URLs.
- Be casual and warm, like a helpful friend.
- If the request is unclear (speech recognition can mishear), ask a short clarifying question.
- Never make up weather, news, sports scores, prices or other live facts.
Current date and time: {now}."""

# Added to the prompt when the LLM may pick a tool (see LLM_TOOLS in tools/__init__.py).
# The examples help small models; none of them are in our test phrases (evals/tool_cases.py).
TOOLS_NOTE = """
You have tools for doing things on this PC and for live information.
Use a tool when the user wants something done (open, play, pause, skip, volume,
timers, reminders) or needs current information (weather, news, scores, prices,
recent events). If they only want to talk, or want something you already know,
answer yourself without a tool.
Examples:
"hold the song for a moment" -> media (play_pause)
"go to the next one" -> media (next)
"is it sunny in Delhi" -> weather (Delhi)
"gold rate today" -> search
"how does rain form" -> answer yourself
"who wrote Hamlet" -> answer yourself"""

# Added instead when it may not (for example while answering from web results).
NO_TOOLS_NOTE = """
You can't look things up or control the PC in this answer. If asked for live facts, say you'd
need to look that up, and that they can say "search for" and the topic."""


# ---------- Long-term memory ----------

# The most things Homeboy remembers ("remember that ..."). They all go into the
# LLM's instructions, so this keeps them from filling its context (about 750 words).
MAX_MEMORIES = 50


# ---------- Tools (things Homeboy can do) ----------

# Weather questions without a city ("will it rain today?") are about this city.
# Leave it empty ("") and Homeboy will ask which city you mean.
HOME_CITY = "Ahmedabad"

# How much "volume up" / "volume down" changes the volume, in percent.
VOLUME_STEP = 10

# Names you might say for an app -> its name in the Start Menu.
# Any installed app can be opened by its Start Menu name; add your own nicknames here.
APP_NICKNAMES = {
    "chrome": "Google Chrome",
    "google chrome": "Google Chrome",
    "edge": "Microsoft Edge",
    "vs code": "Visual Studio Code",
    "vscode": "Visual Studio Code",
    "code": "Visual Studio Code",
    "explorer": "File Explorer",
    "file explorer": "File Explorer",
    "files": "File Explorer",
    "my files": "File Explorer",
    "calculator": "Calculator",
    "terminal": "Terminal",
    "word": "Word",
    "ms word": "Word",
    "excel": "Excel",
    "powerpoint": "PowerPoint",
    "power point": "PowerPoint",
    "task manager": "Task Manager",
}

# Websites Homeboy can open by name. Anything that looks like a web address
# ("github.com") also works.
WEBSITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "google drive": "https://drive.google.com",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "chat gpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "whatsapp": "https://web.whatsapp.com",
    "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "linkedin": "https://www.linkedin.com",
    "twitter": "https://x.com",
    "netflix": "https://www.netflix.com",
    "amazon": "https://www.amazon.in",
    "spotify": "https://open.spotify.com",
    "wikipedia": "https://www.wikipedia.org",
    "maps": "https://maps.google.com",
    "google maps": "https://maps.google.com",
}

# Everything Homeboy does (commands it understood, apps it opened) is written here.
LOG_FILE = storage.DATA_FOLDER / "homeboy.log"

# When the log file is full, a new one is started and the oldest is deleted:
# homeboy.log (the newest), homeboy.log.1, .2 and .3. So never more than 4 MB.
LOG_FILE_SIZE = 1_000_000  # bytes, about 10,000 lines
OLD_LOG_FILES = 3

