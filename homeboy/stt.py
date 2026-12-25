"""Speech to text: listen on the microphone and turn your speech into text.

Uses Google's free speech recognition, so it needs internet.
"""
import logging

import speech_recognition as sr

from homeboy import config, status

log = logging.getLogger("homeboy")

recognizer = sr.Recognizer()
recognizer.dynamic_energy_threshold = True  # keep adjusting to room noise
recognizer.pause_threshold = 0.8            # this much silence (seconds) = you finished talking


def calibrate(seconds: float = 1) -> None:
    """Measure the room's background noise so we can tell it apart from speech.

    Call this once at startup, before the first listen().
    """
    with sr.Microphone() as mic:
        recognizer.adjust_for_ambient_noise(mic, duration=seconds)


def listen(wait_seconds: float | None = 5, max_seconds: float | None = 10) -> str | None:
    """Record one thing you say and return it as text.

    wait_seconds: how long to wait for you to start talking (None = forever).
    max_seconds:  the longest a single recording can be.

    Returns:
        the text you said,
        ""   if it heard something but couldn't understand it,
        None if nobody spoke within wait_seconds, or the mic was muted.
    """
    try:
        with sr.Microphone() as mic:
            # When muted, pretend the sound ended: that makes the recognizer stop at once.
            read = mic.stream.read
            mic.stream.read = lambda size: b"" if status.muted.is_set() else read(size)
            audio = recognizer.listen(mic, timeout=wait_seconds, phrase_time_limit=max_seconds)
    except sr.WaitTimeoutError:
        return None  # nobody spoke

    if status.muted.is_set():
        return None  # muted halfway: throw the recording away, don't send it to Google
    return to_text(audio)


def to_text(audio: sr.AudioData) -> str:
    """Turn recorded speech into text. Returns "" if it couldn't make out the words."""
    try:
        return recognizer.recognize_google(audio, language=config.LANGUAGE)
    except sr.UnknownValueError:
        return ""  # heard something, but couldn't make out the words
    except sr.RequestError as error:
        print(f"[stt] Google speech service error: {error}")
        log.warning("Google speech recognition failed: %s", error)
        status.problem = "I can't reach Google, so I can't understand you. Is the internet working?"
        return ""


def transcribe(samples: bytes, sample_rate: int) -> str:
    """Turn raw recorded audio (16-bit mono) into text. Returns "" if it couldn't."""
    return to_text(sr.AudioData(samples, sample_rate, 2))  # 2 = bytes per sample


# Run this file on its own to test your microphone.
if __name__ == "__main__":
    calibrate()
    print("Say something...")
    text = listen()
    print(text if text else "Couldn't understand.")
