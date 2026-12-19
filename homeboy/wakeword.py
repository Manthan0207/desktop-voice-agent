"""Offline wake word: hears "homeboy" on your PC, without sending anything online.

Uses sherpa-onnx keyword spotting with a small ready-made English model
(trained by the sherpa-onnx team on 10,000 hours of English). There's nothing
to train: we give it the wake word as text, it splits the word into sounds,
and listens for those sounds. So any English word works (WAKE_SPELLINGS in config.py).

The model (about 5 MB) is downloaded once, the first time, into your data folder.
If that fails (no internet, for example), Homeboy uses Google to hear the wake
word instead, like before.

Run this file on its own to test it with your mic:
    uv run python -m homeboy.wakeword
"""
import io
import tarfile

import numpy as np
import pyaudio
import requests
import sentencepiece
import sherpa_onnx

from homeboy import config, storage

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

    def wait(self) -> None:
        """Wait until the wake word is heard. Frees the microphone afterwards."""
        listening = self.spotter.create_stream()  # fresh each time: old sound can't wake it
        mic = self.audio.open(rate=RATE, channels=1, format=pyaudio.paInt16,
                              input=True, frames_per_buffer=CHUNK)
        try:
            while True:
                raw = mic.read(CHUNK, exception_on_overflow=False)
                samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
                if self.heard(listening, samples):
                    return
        finally:
            mic.stop_stream()
            mic.close()

    def close(self) -> None:
        self.audio.terminate()


# Run this file on its own to test the wake word with your mic.
if __name__ == "__main__":
    detector = WakeWordDetector()
    print(f"Say '{detector.name}'... (Ctrl+C to quit)")
    count = 0
    try:
        while True:
            detector.wait()
            count += 1
            print(f"Wake word heard! ({count})")
    except KeyboardInterrupt:
        pass
    finally:
        detector.close()
