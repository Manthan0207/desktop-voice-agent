"""The speaker: says sentences out loud in the background, and can be stopped instantly.

Two helper threads do the work, so the rest of Homeboy never has to wait:

  say("Hi.") ──► [sentences queue] ──► maker thread ──► [audio queue] ──► player thread ──► speakers
                                       (text → audio)                     (plays in tiny pieces)

While one sentence is playing, the maker is already turning the next one into
audio, so there are no gaps between sentences.

stop() cuts off the sound mid-word and skips everything that was still waiting.
"""
import queue
import threading
import time

import pyaudio

from homeboy.tts import SAMPLE_RATE, clean_for_speech, text_to_audio

# We play the sound in small pieces and check for stop() between them.
# 1024 samples is about 0.04 seconds, so stopping feels instant.
PIECE_SIZE = 1024 * 2  # in bytes: each sample takes 2 bytes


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

        # Open the sound output here, before the threads start. Starting the audio
        # system from a background thread while the microphone is also starting
        # crashes the program, so it must happen first, on the main thread.
        self.output = pyaudio.PyAudio().open(
            format=pyaudio.paInt16, channels=1, rate=SAMPLE_RATE, output=True
        )

        # daemon=True: these threads close by themselves when Homeboy quits.
        threading.Thread(target=self._make_audio, daemon=True).start()
        threading.Thread(target=self._play_audio, daemon=True).start()

    def say(self, text: str) -> None:
        """Add a sentence to say. Returns right away; it's spoken in the background."""
        text = clean_for_speech(text)
        if text:
            self.sentences.put((self.round, text))

    def say_and_wait(self, text: str) -> None:
        """Say a sentence and wait until it's finished."""
        self.say(text)
        self.wait()

    def stop(self) -> None:
        """Stop talking right now, and forget everything that was waiting to be said."""
        self.round += 1

    def is_busy(self) -> bool:
        """True while there's anything still to say or still playing."""
        # unfinished_tasks counts the items that were added to a queue but
        # not marked as fully handled yet (see task_done() below).
        return self.sentences.unfinished_tasks > 0 or self.audio.unfinished_tasks > 0

    def wait(self) -> None:
        """Wait until everything has been said."""
        while self.is_busy():
            time.sleep(0.05)

    # ----- The two background threads -----

    def _make_audio(self) -> None:
        """Maker thread: turn each waiting sentence into audio."""
        while True:
            round_number, text = self.sentences.get()  # waits until there's a sentence

            if round_number == self.round:  # skip sentences from before a stop()
                try:
                    sound = text_to_audio(text)
                    self.audio.put((round_number, text, sound))
                except Exception as error:  # e.g. no internet
                    print(f"[speaker] couldn't turn text into audio: {error}")

            # Mark it handled only after the audio is in the next queue,
            # so is_busy() never sees a moment where both queues look empty.
            self.sentences.task_done()

    def _play_audio(self) -> None:
        """Player thread: play each waiting sound, a tiny piece at a time."""
        while True:
            round_number, text, sound = self.audio.get()  # waits until there's audio

            if round_number == self.round:
                print(f"Homeboy: {text}")
                self.spoken.append(text)
                for start in range(0, len(sound), PIECE_SIZE):
                    if round_number != self.round:
                        break  # stop() was called: cut it off here
                    self.output.write(sound[start:start + PIECE_SIZE])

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
