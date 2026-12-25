"""Offline wake word: hears "homeboy" on your PC, without sending anything online.

Uses sherpa-onnx keyword spotting with a small ready-made English model
(trained by the sherpa-onnx team on 10,000 hours of English). There's nothing
to train: we give it the wake word as text, it splits the word into sounds,
and listens for those sounds. So any English word works (WAKE_SPELLINGS in config.py).

The model (about 5 MB) is downloaded once, the first time, into your data folder.
If that fails (no internet, for example), Homeboy uses Google to hear the wake
word instead, like before.

After the wake word, it keeps recording until you stop talking, so
"homeboy, what time is it" works in one breath. The detector notices the wake
word a moment late, when the next word has already begun, so the last 0.4
seconds before that moment are kept too. (Keeping nothing cut off "what" in our
test; keeping 1.5 seconds made Google hear "homeboy" as "Mumbai".)

Run this file on its own to test it with your mic:
    uv run python -m homeboy.wakeword
"""
import io
import tarfile
from collections import deque

import numpy as np
import pyaudio
import requests
import sentencepiece
import sherpa_onnx

from pywebrtc_audio import VoiceDetector

from homeboy import config, status, storage
from homeboy.barge_in import FRAME, LOUDER_BY_DB, SPEECH_CHANCE, loudness_db

MODEL_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/"
             "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01.tar.bz2")
# The files we need from the download (the small "int8" versions of the model).
MODEL_FILES = {
    "encoder": "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
    "decoder": "decoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
    "joiner": "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
    "tokens": "tokens.txt",
    "bpe": "bpe.model",  # how to split a word into the sounds the model knows
}
RATE = 16000                 # the model wants 16,000 samples per second
CHUNK = RATE // 10           # read the mic 0.1 seconds at a time

KEEP_BEFORE = 4              # chunks kept from just before the wake word was noticed (0.4 seconds)
WAIT_TO_START = 50           # after the wake word, wait this long for you to talk (5 seconds)
DONE_AFTER = 8               # this much quiet means you've finished (0.8 seconds)
LONGEST = 150                # the longest question we record (15 seconds)


def model_folder():
    return storage.DATA_FOLDER / "wakeword-model"


def download_model() -> None:
    """Download the model once. Only the files in MODEL_FILES are kept."""
    folder = model_folder()
    if all((folder / name).exists() for name in MODEL_FILES.values()):
        return
    print("[wake] Downloading the offline wake word model (20 MB, only this once)...")
    reply = requests.get(MODEL_URL, timeout=120)
    reply.raise_for_status()
    unpack(reply.content, folder)


def unpack(archive: bytes, folder) -> None:
    """Take the files we need out of the downloaded archive.

    We copy each file's contents ourselves, by its name only, so nothing in the
    archive can write anywhere outside our folder.
    """
    folder.mkdir(parents=True, exist_ok=True)
    wanted = set(MODEL_FILES.values())
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:bz2") as tar:
        for member in tar.getmembers():
            name = member.name.split("/")[-1]
            if member.isfile() and name in wanted:
                (folder / name).write_bytes(tar.extractfile(member).read())
                wanted.discard(name)
    if wanted:
        raise RuntimeError(f"The download is missing {sorted(wanted)}")


def make_keywords_file() -> str:
    """Write the wake words as the model's sounds: "homeboy" -> "▁HOME B O Y"."""
    splitter = sentencepiece.SentencePieceProcessor(model_file=str(model_folder() / MODEL_FILES["bpe"]))
    lines = [" ".join(splitter.encode(word.upper(), out_type=str)) for word in config.WAKE_SPELLINGS]
    path = model_folder() / "keywords.txt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


class WakeWordDetector:
    def __init__(self) -> None:
        download_model()
        folder = model_folder()
        self.spotter = sherpa_onnx.KeywordSpotter(
            tokens=str(folder / MODEL_FILES["tokens"]),
            encoder=str(folder / MODEL_FILES["encoder"]),
            decoder=str(folder / MODEL_FILES["decoder"]),
            joiner=str(folder / MODEL_FILES["joiner"]),
            keywords_file=make_keywords_file(),
            keywords_threshold=config.WAKE_THRESHOLD,
            num_threads=1,  # one thread is plenty: it uses about 3% of it
        )
        self.voice_detector = VoiceDetector(sample_rate=RATE)  # "is someone talking?"
        self.name = config.WAKE_WORD
        self.audio = pyaudio.PyAudio()

    def heard(self, listening, samples: np.ndarray) -> bool:
        """Give the detector more sound. True if the wake word is in it.

        listening: from self.spotter.create_stream(), it remembers the sound so far.
        samples:   sound as numbers between -1 and 1, 16,000 per second.
        """
        listening.accept_waveform(RATE, samples)
        while self.spotter.is_ready(listening):
            self.spotter.decode_stream(listening)
            if self.spotter.get_result(listening):
                self.spotter.reset_stream(listening)
                return True
        return False

    def wait(self, on_heard=None) -> bytes | None:
        """Wait for the wake word, then record what's said with it.

        Returns None if the mic was muted before the wake word was heard.

        on_heard: called the moment the wake word is heard (Homeboy beeps).
        Returns the recording of what was said after the wake word (16-bit
        samples, 16,000 a second), or b"" if nothing was said.
        """
        mic = self.audio.open(rate=RATE, channels=1, format=pyaudio.paInt16,
                              input=True, frames_per_buffer=CHUNK)

        def mic_chunks():
            while not status.muted.is_set():
                yield np.frombuffer(mic.read(CHUNK, exception_on_overflow=False), dtype=np.int16)

        try:
            return self.listen(mic_chunks(), on_heard)
        finally:
            mic.stop_stream()
            mic.close()

    def listen(self, chunks, on_heard=None) -> bytes | None:
        """The work of wait(), for any sound: the mic, or a recording in tests.

        chunks: pieces of sound, 0.1 seconds each, as 16-bit numbers.
        """
        chunks = iter(chunks)  # step 2 carries on from where step 1 stopped
        listening = self.spotter.create_stream()  # fresh each time: old sound can't wake it
        before = deque(maxlen=KEEP_BEFORE)        # the last 0.4 seconds
        quiet_levels = deque(maxlen=300)          # loudness of the last 30 seconds, for the room's noise

        # 1. Wait for the wake word.
        woke_up = False
        for chunk in chunks:
            before.append(chunk)
            quiet_levels.append(loudness_db(chunk))
            if self.heard(listening, chunk.astype(np.float32) / 32768):
                woke_up = True
                break
        if not woke_up:
            return None  # the sound ran out: the mic was muted
        if on_heard:
            on_heard()

        # 2. Record until they stop talking. The quieter moments are the room itself.
        room_noise = float(np.percentile(quiet_levels, 20))
        recording = list(before)
        talked = False
        quiet_for = 0
        for waited, chunk in enumerate(chunks, start=1):
            recording.append(chunk)
            if self.has_speech(chunk, room_noise):
                talked, quiet_for = True, 0
            else:
                quiet_for += 1
            if talked and quiet_for >= DONE_AFTER:
                break
            if (not talked and waited >= WAIT_TO_START) or waited >= LONGEST:
                break
        return np.concatenate(recording).tobytes() if talked else b""

    def has_speech(self, chunk: np.ndarray, room_noise: float) -> bool:
        """Is someone talking in this 0.1 seconds? (At least 3 of its 10 ms pieces sound like speech.)"""
        talking = 0
        for start in range(0, len(chunk) - FRAME + 1, FRAME):
            piece = chunk[start:start + FRAME]
            if (loudness_db(piece) > room_noise + LOUDER_BY_DB
                    and self.voice_detector.process(piece) > SPEECH_CHANCE):
                talking += 1
        return talking >= 3

    def close(self) -> None:
        self.audio.terminate()


# Run this file on its own to test the wake word with your mic.
if __name__ == "__main__":
    detector = WakeWordDetector()
    print(f"Say '{detector.name}'... (Ctrl+C to quit)")
    count = 0
    try:
        while True:
            said = detector.wait(on_heard=lambda: print("Wake word heard!", end=" "))
            count += 1
            print(f"({count}) Recorded {len(said) / 2 / RATE:.1f} s after it.")
    except KeyboardInterrupt:
        pass
    finally:
        detector.close()
