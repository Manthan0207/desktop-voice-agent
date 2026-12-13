"""Text to speech: read text out loud with your Windows voice. Works offline."""
import re

import pyttsx3

from homeboy import config


def clean_for_speech(text: str) -> str:
    """Remove formatting that sounds silly when read aloud (like ** or #)."""
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)  # code blocks
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)     # [label](link) -> label
    text = re.sub(r"https?://\S+", "", text)                  # web links
    text = re.sub(r"^\s*[-•]\s+", "", text, flags=re.MULTILINE)  # bullet points
    text = re.sub(r"[*_#`>|~]", "", text)                     # other markdown symbols
    text = re.sub(r"\s+", " ", text)                          # extra spaces and newlines
    return text.strip()


def speak(text: str) -> None:
    """Say the text out loud. Waits until it's done talking."""
    text = clean_for_speech(text)
    if not text:
        return
    print(f"Homeboy: {text}")

    # A fresh engine each time is the most reliable on Windows
    # (and works when the Streamlit app calls this from different threads).
    engine = pyttsx3.init()
    engine.setProperty("rate", config.SPEECH_RATE)
    engine.say(text)
    engine.runAndWait()


# Run this file on its own to test your speakers.
if __name__ == "__main__":
    speak("Hello, how are you?")
