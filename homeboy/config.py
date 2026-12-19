"""All of Homeboy's settings in one place.

Want to change how Homeboy behaves? Start here.
A few settings can also be changed on the Settings page (uv run streamlit run app.py).
Those are saved in your data folder (see storage.py) and win over the defaults here.
Secret keys are not written here: they are read from .env files.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

from homeboy import storage

# Read the API keys into environment variables: first the project's .env,
# then the one in your data folder (keys saved from the Settings page win).
load_dotenv(override=True)
load_dotenv(storage.keys_file(), override=True)

PROJECT_FOLDER = Path(__file__).parent.parent


# ---------- Wake word ----------

WAKE_WORD = "homeboy"

# Google often writes "homeboy" as "home boy", or hears "homie".
# This pattern accepts all of them.
WAKE_WORD_PATTERN = r"\b(home ?boy|homie)\b"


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
#   url:      where its API is (Anthropic doesn't need one, it has its own library)
#   key_name: the name of its API key in the .env file
PROVIDERS = {
    "ollama": {"label": "Ollama (on your PC, free, private)",
               "url": "http://localhost:11434/v1", "key_name": ""},
    "openai": {"label": "OpenAI (ChatGPT models)",
               "url": "https://api.openai.com/v1", "key_name": "OPENAI_API_KEY"},
    "anthropic": {"label": "Anthropic (Claude models)",
                  "url": "", "key_name": "ANTHROPIC_API_KEY"},
    "groq": {"label": "Groq (fast, has a free tier)",
             "url": "https://api.groq.com/openai/v1", "key_name": "GROQ_API_KEY"},
    "openrouter": {"label": "OpenRouter (many models, some free)",
                   "url": "https://openrouter.ai/api/v1", "key_name": "OPENROUTER_API_KEY"},
}

# Which LLM to use, and which of its models. Pick them on the Settings page;
# these are the defaults until you do.
LLM_PROVIDER = storage.get_setting("llm_provider", "ollama")
LLM_MODEL = storage.get_setting("llm_model", "qwen2.5:3b")

# Ollama only: how long it keeps the model in memory after the last question.
# Loading it again takes a few extra seconds, but while loaded it uses about 2.2 GB of RAM.
OLLAMA_KEEP_ALIVE = "30m"

# How many past messages the LLM sees. Older ones are left out.
MAX_HISTORY = 20

# Instructions for the LLM. {now} is replaced with the current date and time.
SYSTEM_PROMPT = """You are Homeboy, a friendly voice assistant running on the user's Windows PC.
Everything you say is read aloud by a text-to-speech engine, so:
- Keep answers short: one to three sentences unless the user asks for detail.
- Speak in plain conversational sentences. No markdown, lists, code blocks, emojis or URLs.
- Be casual and warm, like a helpful friend.
- If the request is unclear (speech recognition can mishear), ask a short clarifying question.
- You cannot look things up or control the PC yourself. Never make up weather, news, sports scores,
  prices or other live facts. Instead say you'd need to look that up, and that they can say
  "search for" and the topic. If asked to do something on the PC, say you can't do that one yet.
Current date and time: {now}."""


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


# ---------- Offline wake word (Picovoice, unused for now) ----------
# Picovoice ended its free tier, so this stays off while the key is empty.
# The plan is to replace it with openWakeWord later.

PICOVOICE_ACCESS_KEY = os.getenv("PICOVOICE_ACCESS_KEY", "")
WAKE_MODEL_PATH = PROJECT_FOLDER / "wakewords" / "homeboy_en_windows.ppn"
FALLBACK_KEYWORD = "jarvis"  # built-in word, used if the homeboy model file is missing
WAKE_SENSITIVITY = 0.6       # 0 to 1. Higher wakes up more easily.
