"""Barge-in: notice when the user starts talking while Homeboy is talking.

The hard part is that the microphone also hears Homeboy's own voice from the
speakers. So for every 10 ms of sound we:

  1. Remove Homeboy's own voice from what the mic heard (echo cancellation).
     We know exactly what we played, so WebRTC can subtract it.
  2. Check what's left. It counts as "the user is talking" only if:
       - it sounds like speech (voice detector's guess is above SPEECH_CHANCE),
       - it's clearly louder than the room's usual background noise,
       - and both stay true for NEEDED_MS in a row.

experiments/echo_test.py tests this same rule on your own PC.
"""
from collections import deque

import numpy as np
from pywebrtc_audio import EchoCanceller, VoiceDetector

RATE = 16000  # samples per second (the echo canceller works at 16000)
FRAME = 160   # samples in 10 ms

LOUDER_BY_DB = 10    # must be this much louder than the room's background noise
SPEECH_CHANCE = 0.5  # voice detector's guess (0 to 1) must be above this
NEEDED_MS = 200      # and both must hold for this long in a row


def loudness_db(samples: np.ndarray) -> float:
    """How loud a piece of sound is, in decibels."""
    power = np.mean(samples.astype(np.float64) ** 2)
    return 10 * np.log10(power + 1e-9)


class BargeInDetector:
    def __init__(self) -> None:
        self.echo_canceller = EchoCanceller(sample_rate=RATE)
        self.voice_detector = VoiceDetector(sample_rate=RATE)

        # Loudness of the last 3 seconds of quiet moments (when Homeboy isn't talking).
        self.quiet_levels = deque(maxlen=300)
        self.room_noise = 20.0  # a typical value, replaced once we've measured the room

        self.speech_frames = 0  # how many 10 ms pieces in a row looked like the user talking

    def note_quiet(self, mic_piece: np.ndarray) -> None:
        """Call this while Homeboy is silent, to keep learning the room's background noise."""
        self.quiet_levels.append(loudness_db(mic_piece))

    def start(self) -> None:
        """Call this when Homeboy starts talking."""
        if len(self.quiet_levels) > 50:
            # The quieter moments are the room itself. Louder ones may be someone
            # talking, so take a low value (the 20th percentile), not the average.
            self.room_noise = float(np.percentile(self.quiet_levels, 20))
        self.speech_frames = 0

    def clean(self, mic_piece: np.ndarray, played_piece: np.ndarray) -> np.ndarray:
        """Remove Homeboy's own voice from 10 ms of microphone sound."""
        return np.asarray(self.echo_canceller.process(mic_piece, played_piece), dtype=np.int16)

    def is_speech(self, clean_piece: np.ndarray) -> bool:
        """Does this 10 ms (already cleaned) look like the user talking?"""
        is_loud = loudness_db(clean_piece) > self.room_noise + LOUDER_BY_DB
        sounds_like_speech = self.voice_detector.process(clean_piece) > SPEECH_CHANCE
        return is_loud and sounds_like_speech

    def user_started_talking(self, clean_piece: np.ndarray) -> bool:
        """True once the user has been talking for NEEDED_MS in a row."""
        if self.is_speech(clean_piece):
            self.speech_frames += 1
        else:
            self.speech_frames = 0
        return self.speech_frames >= NEEDED_MS // 10
