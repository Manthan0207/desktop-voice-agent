"""Echo test: can Homeboy hear YOU while it's talking, without hearing ITSELF?

Run with:  uv run python -m experiments.echo_test

What happens:
  1. Homeboy talks for about 15 seconds on your speakers.
  2. Stay quiet for the first 5 seconds. Then talk over it (say anything).
  3. The script records the microphone the whole time, removes Homeboy's own
     voice from the recording (echo cancellation), and shows when it would
     have decided "the user is talking, stop!".

A good result: no interruptions while you were quiet, and one shortly after
you started talking. It also saves two files so you can listen for yourself:
  echo_raw.wav    what the microphone heard
  echo_clean.wav  the same, after removing Homeboy's voice
Use your normal speaker volume. Loud volume is the hardest case.
"""
import wave

import numpy as np
import pyaudio
from pywebrtc_audio import EchoCanceller, VoiceDetector

from homeboy.tts import text_to_audio

RATE = 16000        # samples per second (the echo canceller works at 16000)
FRAME = 160         # we handle the sound in 10 ms pieces (160 samples)
QUIET_SECONDS = 5   # stay quiet for this long, then talk

# Rule for "the user is talking" (step 4 will use the same rule):
LOUDER_BY_DB = 10   # the sound must be this much louder than the room's background noise,
SPEECH_CHANCE = 0.5 # it must sound like speech (voice detector's guess, 0 to 1),
NEEDED_MS = 200     # and both must hold for this long in a row.

TEXT = (
    "Hey, it's Homeboy. This is an echo test. For the first few seconds, please stay quiet. "
    "Now go ahead and talk over me. Say anything you like, while I keep on talking. "
    "I'm checking whether I can still hear you, even though my own voice is coming out of the speakers. "
    "Okay, that's the end of the test."
)


def loudness_db(samples: np.ndarray) -> float:
    """How loud a piece of sound is, in decibels."""
    power = np.mean(samples.astype(np.float64) ** 2)
    return 10 * np.log10(power + 1e-9)


def play_and_record(sound: np.ndarray) -> np.ndarray:
    """Play the sound and record the microphone at the same time, 10 ms at a time.

    Playing and recording in the same loop keeps the two in step, which the
    echo canceller needs.
    """
    audio = pyaudio.PyAudio()
    stream = audio.open(format=pyaudio.paInt16, channels=1, rate=RATE,
                        input=True, output=True, frames_per_buffer=FRAME)
    recorded = []
    for start in range(0, len(sound), FRAME):
        stream.write(sound[start:start + FRAME].tobytes())
        mic_piece = stream.read(FRAME, exception_on_overflow=False)
        recorded.append(np.frombuffer(mic_piece, dtype=np.int16))
    stream.close()
    audio.terminate()
    return np.concatenate(recorded)


def save_wav(path: str, samples: np.ndarray) -> None:
    with wave.open(path, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)  # 16-bit
        file.setframerate(RATE)
        file.writeframes(samples.astype(np.int16).tobytes())


def main() -> None:
    print("Preparing Homeboy's voice...")
    voice = np.frombuffer(text_to_audio(TEXT, sample_rate=RATE), dtype=np.int16)
    one_second_silence = np.zeros(RATE, dtype=np.int16)
    played = np.concatenate([one_second_silence, voice, one_second_silence])
    played = played[:len(played) // FRAME * FRAME]  # whole 10 ms pieces only

    print(f"Playing now. Stay QUIET for {QUIET_SECONDS} seconds, then TALK over Homeboy.")
    mic = play_and_record(played)

    # Measure the room's background noise in the first second (before Homeboy talks).
    # Skip the first 0.3 s, where some microphones click on.
    room_noise = np.median([loudness_db(mic[i:i + FRAME])
                            for i in range(int(0.3 * RATE), RATE, FRAME)])

    # Go through the recording 10 ms at a time, like the real thing would.
    echo_canceller = EchoCanceller(sample_rate=RATE)
    voice_detector = VoiceDetector(sample_rate=RATE)
    cleaned = []
    talking_frames = 0  # how many 10 ms pieces in a row looked like the user talking
    interruptions = []  # times (in seconds) when Homeboy would have stopped

    for start in range(0, len(mic), FRAME):
        mic_piece = mic[start:start + FRAME]
        played_piece = played[start:start + FRAME]

        # Remove Homeboy's own voice from what the mic heard.
        clean_piece = np.asarray(echo_canceller.process(mic_piece, played_piece), dtype=np.int16)
        cleaned.append(clean_piece)

        is_loud = loudness_db(clean_piece) > room_noise + LOUDER_BY_DB
        sounds_like_speech = voice_detector.process(clean_piece) > SPEECH_CHANCE

        if is_loud and sounds_like_speech:
            talking_frames += 1
        else:
            talking_frames = 0

        if talking_frames == NEEDED_MS // 10:
            interruptions.append(start / RATE)

    cleaned = np.concatenate(cleaned)
    save_wav("echo_raw.wav", mic)
    save_wav("echo_clean.wav", cleaned)

    # Report.
    talk_from = 1 + QUIET_SECONDS  # Homeboy starts after 1 s of silence
    print()
    print(f"Room noise:                {room_noise:5.1f} dB")
    print(f"Microphone while talking:  {loudness_db(mic[RATE:]):5.1f} dB  (before echo cancellation)")
    print(f"After echo cancellation:   {loudness_db(cleaned[RATE:]):5.1f} dB")
    print()
    false_alarms = [t for t in interruptions if t < talk_from]
    real_ones = [t for t in interruptions if t >= talk_from]
    print(f"Would have interrupted while you were quiet: {len(false_alarms)} times "
          f"{[round(t, 1) for t in false_alarms]}  (should be 0)")
    if real_ones:
        print(f"First interruption after you started talking: {real_ones[0]:.1f} s "
              f"(you were asked to start at about {talk_from} s)")
    else:
        print("Never noticed you talking. Try talking louder, or lower LOUDER_BY_DB.")
    print()
    print("Saved echo_raw.wav and echo_clean.wav: listen to hear the difference.")


if __name__ == "__main__":
    main()
