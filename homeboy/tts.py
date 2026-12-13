"""Text to speech: turn text into sound, using Microsoft Edge's free online voices.

edge-tts gives us the sound as an MP3. We turn that into raw audio (a list of
sound samples) ourselves, so we can play it in small pieces and stop at any time.
"""
import re

import edge_tts
import miniaudio
import pyaudio

from homeboy import config

SAMPLE_RATE = 24000  # sound samples per second (the rate edge-tts voices use)


def clean_for_speech(text: str) -> str:
    """Remove formatting that sounds silly when read aloud (like ** or #)."""
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)  # code blocks
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)     # [label](link) -> label
    text = re.sub(r"https?://\S+", "", text)                  # web links
    text = re.sub(r"^\s*[-•]\s+", "", text, flags=re.MULTILINE)  # bullet points
    text = re.sub(r"[*_#`>|~]", "", text)                     # other markdown symbols
    text = re.sub(r"\s+", " ", text)                          # extra spaces and newlines
    return text.strip()


def text_to_audio(text: str, sample_rate: int = SAMPLE_RATE) -> bytes:
    """Turn text into raw audio: 16-bit mono samples, sample_rate samples per second.

    Needs internet. Takes about a second for a normal sentence.
    """
    # 1. Ask edge-tts for the spoken text. It arrives as MP3, in pieces.
    mp3 = b""
    voice = edge_tts.Communicate(text, config.VOICE, rate=config.SPEECH_RATE)
    for piece in voice.stream_sync():
        if piece["type"] == "audio":
            mp3 += piece["data"]

    # 2. Decode the MP3 into raw samples we can play directly.
    sound = miniaudio.decode(
        mp3,
        output_format=miniaudio.SampleFormat.SIGNED16,
        nchannels=1,
        sample_rate=sample_rate,
    )
    return sound.samples.tobytes()


def speak(text: str) -> None:
    """Say the text out loud and wait until it's done. Can't be interrupted.

    For speech that can be stopped halfway, use the Speaker in speaker.py.
    """
    text = clean_for_speech(text)
    if not text:
        return
    print(f"Homeboy: {text}")
    sound = text_to_audio(text)

    audio = pyaudio.PyAudio()
    stream = audio.open(format=pyaudio.paInt16, channels=1, rate=SAMPLE_RATE, output=True)
    stream.write(sound)
    stream.close()
    audio.terminate()


# Run this file on its own to test your speakers and the voice.
if __name__ == "__main__":
    speak("Hey, it's Homeboy. How do I sound?")
