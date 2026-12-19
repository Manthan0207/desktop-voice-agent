"""Tests for the offline wake word setup. No mic and no download needed."""
import io
import tarfile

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
