"""Does the offline detector hear "homeboy", and ignore words that sound like it? Run with:

    uv run python -m evals.wake_word

Six computer voices (Indian, US, UK and Australian English) say phrases with
"homeboy", and sentences that only sound close ("the boy went home"). Needs
internet for the voices, and takes a minute or two.

Then the question said with it: "homeboy, what time is it" in one breath, with
a pause after "homeboy", or with nothing after it. Google turns the recording
into text, as in real use.

Computer voices are clean, so real use (your voice, a fan, the TV) will be a bit
worse. The real test is your own: uv run python -m homeboy.wakeword
"""
import edge_tts
import miniaudio
import numpy as np

from assistant import question_in
from homeboy import config
from homeboy.wakeword import CHUNK, RATE, WakeWordDetector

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


# (what's said, the question that must come out, exactly). "|" is a pause of 1.2 seconds.
WITH_QUESTION = [
    ("Homeboy, what time is it?", "what time is it"),
    ("Homeboy, set a timer for five minutes.", "set a timer for 5 minutes"),
    ("Hey homeboy, open Spotify.", "open spotify"),
    ("Homeboy | what's the weather in Pune?", "what's the weather in pune"),
    ("Homeboy | open Spotify.", "open spotify"),
    ("Homeboy", ""),  # only the wake word: no question
]


def silence(seconds: float) -> np.ndarray:
    return np.zeros(int(RATE * seconds), dtype=np.float32)


def as_mic(samples: np.ndarray) -> list[np.ndarray]:
    """Cut sound into 0.1 second 16-bit pieces, like the mic gives them, with a
    little background hiss (a real room is never silent), and 8 seconds of quiet
    after it so the recorder can notice the question ended."""
    samples = np.concatenate([silence(2), samples, silence(8)])
    hiss = np.random.default_rng(0).normal(0, 0.002, len(samples))
    sound = np.clip((samples + hiss) * 32767, -32768, 32767).astype(np.int16)
    return [sound[i:i + CHUNK] for i in range(0, len(sound) - CHUNK + 1, CHUNK)]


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
    print(f"Woke up by mistake:  {false_wakes}/{len(SOUNDS_CLOSE) * len(VOICES)}\n")

    right = 0
    for text, must_have in WITH_QUESTION:
        for voice in VOICES[:3]:
            parts = [speech(part.strip(), voice) for part in text.split("|")]
            sound = np.concatenate([np.concatenate([p, silence(1.2)]) for p in parts[:-1]] + [parts[-1]])
            question = question_in(detector.listen(as_mic(sound)))
            ok = question.lower() == must_have
            right += ok
            print(f"{'ok   ' if ok else 'WRONG'}  {text!r} ({voice}) -> question {question!r}")
    print(f"Question said with the wake word: {right}/{len(WITH_QUESTION) * 3}")
    detector.close()


if __name__ == "__main__":
    main()
