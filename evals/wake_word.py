"""Does the offline detector hear "homeboy", and ignore words that sound like it? Run with:

    uv run python -m evals.wake_word

Six computer voices (Indian, US, UK and Australian English) say phrases with
"homeboy", and sentences that only sound close ("the boy went home"). Needs
internet for the voices, and takes a minute or two.

Computer voices are clean, so real use (your voice, a fan, the TV) will be a bit
worse. The real test is your own: uv run python -m homeboy.wakeword
"""
import edge_tts
import miniaudio
import numpy as np

from homeboy import config
from homeboy.wakeword import RATE, WakeWordDetector

VOICES = ["en-IN-PrabhatNeural", "en-IN-NeerjaNeural", "en-US-GuyNeural",
          "en-US-JennyNeural", "en-GB-RyanNeural", "en-AU-NatashaNeural"]

# Should wake it up.
SAYS_IT = ["homeboy", "hey homeboy", "homeboy, what time is it?", "Homeboy, set a timer for five minutes."]

# Should NOT wake it up.
SOUNDS_CLOSE = [
    "I went home today.", "The boy went home.", "Home sweet home.", "My boy is at home right now.",
    "Homework is done.", "Hold on, buddy.", "How about it, boy?", "Hello there.",
    "The government announced a new budget for roads and homes in the city this morning, "
    "and many people were happy about it.",
]


def speech(text: str, voice: str) -> np.ndarray:
    """A computer voice saying the text, as numbers between -1 and 1, 16,000 per second."""
    mp3 = b"".join(piece["data"] for piece in edge_tts.Communicate(text, voice).stream_sync()
                   if piece["type"] == "audio")
    sound = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16,
                             nchannels=1, sample_rate=RATE)
    samples = np.frombuffer(sound.samples.tobytes(), dtype=np.int16).astype(np.float32) / 32768
    quiet = np.zeros(RATE // 2, dtype=np.float32)  # half a second of silence on each side
    return np.concatenate([quiet, samples, quiet])


def wakes_up(detector: WakeWordDetector, samples: np.ndarray) -> bool:
    return detector.heard(detector.spotter.create_stream(), samples)


def main() -> None:
    detector = WakeWordDetector()
    print(f"Wake words {config.WAKE_SPELLINGS}, threshold {config.WAKE_THRESHOLD}\n")

    heard = 0
    for text in SAYS_IT:
        for voice in VOICES:
            if wakes_up(detector, speech(text, voice)):
                heard += 1
            else:
                print(f"MISSED     {text!r} ({voice})")

    false_wakes = 0
    for text in SOUNDS_CLOSE:
        for voice in VOICES:
            if wakes_up(detector, speech(text, voice)):
                false_wakes += 1
                print(f"WOKE UP    {text!r} ({voice})")

    print(f"\nHeard the wake word: {heard}/{len(SAYS_IT) * len(VOICES)}")
    print(f"Woke up by mistake:  {false_wakes}/{len(SOUNDS_CLOSE) * len(VOICES)}")
    detector.close()


if __name__ == "__main__":
    main()
