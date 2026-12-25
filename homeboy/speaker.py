"""The speaker: says sentences out loud in the background, and notices if you talk over it.

Two helper threads do the work, so the rest of Homeboy never has to wait:

  say("Hi.") ──► [sentences queue] ──► maker thread ──► [audio queue] ──► player thread ──► speakers
                                       (text → audio)                     (plays 10 ms at a time,
                                                                            and hears the mic in
                                                                            the same 10 ms)

While one sentence is playing, the maker is already turning the next one into
audio, so there are no gaps between sentences.

The player plays and records in the same loop, so it knows exactly which bit of
Homeboy's voice the mic was hearing at each moment. That lets it remove its own
voice and notice when YOU start talking (see barge_in.py). When that happens it
stops talking and records what you say, so the start of your words isn't lost.

stop() cuts off the sound mid-word and skips everything that was still waiting.
"""
import logging
import queue
import threading
import time
from collections import deque
from dataclasses import dataclass

import numpy as np
import pyaudio

from homeboy import status
from homeboy.barge_in import FRAME, RATE, BargeInDetector
from homeboy.tts import clean_for_speech, text_to_audio

log = logging.getLogger("homeboy")

SILENCE = np.zeros(FRAME, dtype=np.int16)  # 10 ms of nothing

# When you interrupt, keep this much sound from just before we noticed,
# so your first word isn't cut off.
BEFORE_MS = 500
# Your interruption has ended after this much quiet...
END_AFTER_QUIET_MS = 800
# ...or when it gets this long.
LONGEST_INTERRUPTION_MS = 15000


@dataclass
class Sound:
    """One sentence, turned into audio and waiting to be played."""
    round: int           # the round it belongs to (see Speaker.stop)
    text: str
    samples: np.ndarray  # the audio
    can_interrupt: bool  # can the user stop it by talking over it?


class Speaker:
    def __init__(self) -> None:
        self.sentences = queue.Queue()  # text waiting to be turned into audio
        self.audio = queue.Queue()      # audio waiting to be played

        # Every stop() starts a new "round". Anything left over from an
        # earlier round is skipped. That's how stop() throws away the queue.
        self.round = 0

        # Sentences that actually started playing (even if cut off halfway).
        # Clear it before an answer to see what the user really heard.
        self.spoken = []

        # Set when the user talks over Homeboy. Their words, as raw audio,
        # then arrive in self.interruption once they finish talking.
        self.interrupted = threading.Event()
        self.interruption = queue.Queue()

        self.detector = BargeInDetector()

        # Open the sound device here, before the threads start. Starting the audio
        # system from a background thread while the microphone is also starting
        # crashes the program, so it must happen first, on the main thread.
        # input=True and output=True: one stream that plays and records together.
        self.sound_system = pyaudio.PyAudio()
        self.stream = self._open_stream(mic=True)
        self.mic_wanted = True               # see set_mic
        self.mic_changed = threading.Event()

        # daemon=True: these threads close by themselves when Homeboy quits.
        threading.Thread(target=self._make_audio, daemon=True).start()
        threading.Thread(target=self._play_and_listen, daemon=True).start()

    def say(self, text: str, can_interrupt: bool = False) -> None:
        """Add a sentence to say. Returns right away; it's spoken in the background.

        can_interrupt: if True, the user can stop this sentence by talking over it.
        """
        text = clean_for_speech(text)
        if text:
            self.sentences.put((self.round, text, can_interrupt))

    def say_and_wait(self, text: str) -> None:
        """Say a sentence and wait until it's finished."""
        self.say(text)
        self.wait()

    def stop(self) -> None:
        """Stop talking right now, and forget everything that was waiting to be said."""
        self.round += 1

    def set_mic(self, on: bool) -> None:
        """Open or close the microphone. Closed, Homeboy can still talk, but hears nothing.

        Waits until it's done, so nobody else starts using the mic at the same
        moment (the audio system can crash if two threads do that).
        """
        if on == self.mic_wanted:
            return
        self.mic_changed.clear()
        self.mic_wanted = on
        self.mic_changed.wait(timeout=5)

    def _open_stream(self, mic: bool):
        return self.sound_system.open(
            format=pyaudio.paInt16, channels=1, rate=RATE,
            input=mic, output=True, frames_per_buffer=FRAME,
        )

    def is_busy(self) -> bool:
        """True while there's anything still to say or still playing."""
        # unfinished_tasks counts the items that were added to a queue but
        # not marked as fully handled yet (see task_done() below).
        return self.sentences.unfinished_tasks > 0 or self.audio.unfinished_tasks > 0

    def wait(self) -> None:
        """Wait until everything has been said."""
        while self.is_busy():
            time.sleep(0.05)

    def forget_interruptions(self) -> None:
        """Clear any old interruption, before starting a new answer."""
        self.interrupted.clear()
        while not self.interruption.empty():
            self.interruption.get()

    def get_interruption(self) -> bytes | None:
        """After an interruption: wait for the user to finish, and return what they said.

        Returns raw audio (16-bit mono, RATE samples per second), None if it never
        came, or b"" if the mic was muted meanwhile.
        """
        try:
            return self.interruption.get(timeout=LONGEST_INTERRUPTION_MS / 1000 + 5)
        except queue.Empty:
            return None

    # ----- The two background threads -----

    def _make_audio(self) -> None:
        """Maker thread: turn each waiting sentence into audio."""
        while True:
            round_number, text, can_interrupt = self.sentences.get()  # waits for a sentence

            if round_number == self.round:  # skip sentences from before a stop()
                try:
                    samples = np.frombuffer(text_to_audio(text, sample_rate=RATE), dtype=np.int16)
                    self.audio.put(Sound(round_number, text, samples, can_interrupt))
                except Exception as error:  # e.g. no internet
                    print(f"[speaker] couldn't turn text into audio: {error}")
                    log.warning("couldn't turn text into audio: %s", error)
                    if not status.problem:  # don't hide a more exact message
                        status.problem = "I can't reach my voice service. Is the internet working?"

            # Mark it handled only after the audio is in the next queue,
            # so is_busy() never sees a moment where both queues look empty.
            self.sentences.task_done()

    def _next_sound(self) -> Sound | None:
        """Take the next sound to play from the queue, skipping ones from before a stop().

        Returns None if there's nothing to play right now.
        """
        while not self.audio.empty():
            sound = self.audio.get()
            if sound.round == self.round:
                print(f"Homeboy: {sound.text}")
                self.spoken.append(sound.text)
                return sound
            self.audio.task_done()  # old sound: skip it
        return None

    def _play_and_listen(self) -> None:
        """Player thread: forever, play 10 ms and hear 10 ms of microphone.

        When there's nothing to say it plays silence, so playing and recording
        always stay in step (the echo canceller needs that).
        """
        sound = None      # the sentence playing now (None = nothing)
        position = 0      # how far into it we are, in samples
        recording = None  # while the user is interrupting: their words so far
        quiet_ms = 0      # how long they've been quiet while we record them
        mic_on = True     # is the microphone open? (see set_mic)

        # The last BEFORE_MS of microphone sound (cleaned).
        recent = deque(maxlen=BEFORE_MS // 10)

        while True:
            # 0. Muted or unmuted? Open the sound device again, without or with the mic.
            if mic_on != self.mic_wanted:
                try:
                    new_stream = self._open_stream(mic=self.mic_wanted)
                except OSError as error:  # e.g. the mic was unplugged: try again in a second
                    log.warning("couldn't switch the mic: %s", error)
                    time.sleep(1)
                    continue
                self.stream.close()
                self.stream = new_stream
                mic_on = self.mic_wanted
                self.mic_changed.set()

            # 1. Decide what to play for the next 10 ms.
            if sound is not None and sound.round != self.round:
                # stop() was called: cut this sentence off here.
                sound = None
                self.audio.task_done()

            if sound is None and recording is None:
                sound = self._next_sound()
                position = 0
                if sound is not None:
                    self.detector.start()

            if sound is not None:
                piece = sound.samples[position:position + FRAME]
                if len(piece) < FRAME:  # the last piece may be short: pad it with silence
                    piece = np.concatenate([piece, SILENCE[:FRAME - len(piece)]])
                position += FRAME
            else:
                piece = SILENCE

            status.talking = sound is not None  # the tray icon moves its mouth

            # 2. Play it, and hear what the microphone picked up at the same moment.
            self.stream.write(piece.tobytes())
            if not mic_on:
                mic = SILENCE
            else:
                mic = np.frombuffer(self.stream.read(FRAME, exception_on_overflow=False), dtype=np.int16)
            clean = self.detector.clean(mic, piece)  # the mic, minus Homeboy's own voice
            recent.append(clean)

            # 3. Make sense of what we heard.
            if status.muted.is_set():
                if recording is not None:  # muted while they were interrupting: throw it away
                    self.interruption.put(b"")
                    recording = None

            elif recording is not None:
                # The user is interrupting: record until they go quiet.
                recording.append(clean)
                quiet_ms = 0 if self.detector.is_speech(clean) else quiet_ms + 10
                too_long = len(recording) * 10 >= LONGEST_INTERRUPTION_MS
                if quiet_ms >= END_AFTER_QUIET_MS or too_long:
                    self.interruption.put(np.concatenate(recording).tobytes())
                    recording = None

            elif sound is not None and sound.can_interrupt:
                # We're saying something the user may interrupt. Are they talking?
                if self.detector.user_started_talking(clean):
                    self.interrupted.set()
                    self.stop()
                    recording = list(recent)  # include the start of their words
                    quiet_ms = 0

            elif sound is None and mic_on:
                self.detector.note_quiet(mic)  # learn the room's background noise

            # 4. Finished this sentence?
            if sound is not None and position >= len(sound.samples):
                sound = None
                self.audio.task_done()


# Run this file on its own to test stopping: it starts talking, then stops after 3 seconds.
if __name__ == "__main__":
    speaker = Speaker()
    speaker.say("This is the first sentence, and it is quite a long one so you can hear it get cut off.")
    speaker.say("This second sentence should never be heard.")
    time.sleep(3)
    speaker.stop()
    print("(stopped)")
    speaker.wait()
    speaker.say_and_wait("And now I'm talking again, after the stop.")
