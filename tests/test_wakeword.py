"""Tests for the offline wake word setup. No mic and no download needed."""
import io
import tarfile

import numpy as np
import pytest

import assistant
from homeboy import wakeword


def fake_download(files: dict[str, bytes]) -> bytes:
    """A .tar.bz2 archive holding the given files, like the real model download."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:bz2") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def test_unpack_keeps_only_the_files_we_need(tmp_path):
    files = {f"model/{name}": b"x" for name in wakeword.MODEL_FILES.values()}
    files["model/encoder-big.onnx"] = b"not needed"
    wakeword.unpack(fake_download(files), tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(wakeword.MODEL_FILES.values())


def test_unpack_cant_write_outside_the_folder(tmp_path):
    folder = tmp_path / "model"
    files = {f"model/{name}": b"x" for name in wakeword.MODEL_FILES.values()}
    files["../../tokens.txt"] = b"sneaky"  # a path trying to climb out of the folder
    wakeword.unpack(fake_download(files), folder)
    assert not (tmp_path / "tokens.txt").exists()
    assert sorted(p.name for p in folder.iterdir()) == sorted(wakeword.MODEL_FILES.values())


def test_unpack_notices_a_broken_download(tmp_path):
    with pytest.raises(RuntimeError, match="missing"):
        wakeword.unpack(fake_download({"model/tokens.txt": b"x"}), tmp_path)


def test_falls_back_to_google_if_the_detector_cant_start(monkeypatch):
    def no_internet():
        raise ConnectionError("no internet")
    monkeypatch.setattr(wakeword, "WakeWordDetector", no_internet)
    assert assistant.load_offline_detector() is None


# ----- Recording what's said after the wake word -----
# A stand-in detector: chunks full of 1s are "the wake word", loud chunks are "talking".
# So these tests check only the recording rules, without the model or a mic.

WAKE = np.ones(wakeword.CHUNK, dtype=np.int16)
TALK = np.full(wakeword.CHUNK, 1000, dtype=np.int16)
QUIET = np.zeros(wakeword.CHUNK, dtype=np.int16)


@pytest.fixture
def detector():
    stand_in = wakeword.WakeWordDetector.__new__(wakeword.WakeWordDetector)  # skips loading the model
    stand_in.spotter = type("Spotter", (), {"create_stream": lambda self: None})()
    stand_in.heard = lambda listening, samples: bool(samples[0] == 1 / 32768)
    stand_in.has_speech = lambda chunk, room_noise: chunk[0] == 1000
    return stand_in


def chunks_in(recording: bytes) -> int:
    return len(recording) // 2 // wakeword.CHUNK


def test_records_the_question_until_quiet(detector):
    sound = [QUIET] * 10 + [WAKE] + [TALK] * 20 + [QUIET] * 30
    beeps = []
    recording = detector.listen(sound, on_heard=lambda: beeps.append("beep"))
    assert beeps == ["beep"]
    # 0.4 s before the wake word was noticed (3 quiet + the wake chunk), the
    # talking, and 0.8 s of quiet that ends it.
    assert chunks_in(recording) == wakeword.KEEP_BEFORE + 20 + wakeword.DONE_AFTER


def test_a_short_pause_doesnt_end_the_question(detector):
    sound = [WAKE] + [TALK] * 5 + [QUIET] * 5 + [TALK] * 5 + [QUIET] * 30
    recording = detector.listen(sound)
    assert chunks_in(recording) == 1 + 5 + 5 + 5 + wakeword.DONE_AFTER


def test_only_the_wake_word_gives_nothing(detector):
    sound = [WAKE] + [QUIET] * 100
    assert detector.listen(sound) == b""


def test_waits_a_while_for_the_question_to_start(detector):
    sound = [WAKE] + [QUIET] * 20 + [TALK] * 5 + [QUIET] * 30  # 2 s pause, then the question
    assert detector.listen(sound) != b""


def test_a_very_long_recording_is_cut_off(detector):
    sound = [WAKE] + [TALK] * 400
    assert chunks_in(detector.listen(sound)) == 1 + wakeword.LONGEST


def test_question_in_removes_the_wake_word(monkeypatch):
    monkeypatch.setattr(assistant, "transcribe", lambda recording, rate: "homeboy what time is it")
    assert assistant.question_in(b"sound") == "what time is it"
    monkeypatch.setattr(assistant, "transcribe", lambda recording, rate: "what time is it")
    assert assistant.question_in(b"sound") == "what time is it"
    assert assistant.question_in(b"") == ""
