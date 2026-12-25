"""Tests for the tray icon, muting, and starting with Windows.

They never touch the real startup list: a test registry key is used instead.
"""
import winreg

import pytest

import assistant
from homeboy import icons, startup, status, stt, tray, wakeword

TEST_KEY = r"Software\HomeboyTests"


@pytest.fixture(autouse=True)
def not_muted():
    status.muted.clear()
    yield
    status.muted.clear()
    status.talking = False


@pytest.fixture
def test_registry(monkeypatch):
    monkeypatch.setattr(startup, "RUN_KEY", TEST_KEY + r"\Run")
    monkeypatch.setattr(startup, "TASK_MANAGER_KEY", TEST_KEY + r"\StartupApproved")
    yield
    for key in (r"\Run", r"\StartupApproved", ""):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, TEST_KEY + key)
        except FileNotFoundError:
            pass


# ----- The face -----

def test_every_mood_has_pictures_and_a_title():
    for mood, (_, frames, _) in icons.MOODS.items():
        assert len(icons.animation(mood)) == frames
        assert mood in tray.TITLES


def test_which_face_is_shown(monkeypatch):
    monkeypatch.setattr(status, "doing", "sleeping")
    assert status.mood() == "sleeping"
    status.muted.set()
    assert status.mood() == "muted"
    status.talking = True  # finishing the answer after you muted it
    assert status.mood() == "talking"


# ----- Muting -----

def test_muting_stops_the_wake_word_detector():
    class FakeMic:
        def read(self, size, exception_on_overflow):
            status.muted.set()  # you mute while it's listening
            return bytes(size * 2)
        def stop_stream(self): pass
        def close(self): self.closed = True

    mic = FakeMic()
    detector = wakeword.WakeWordDetector.__new__(wakeword.WakeWordDetector)  # skips loading the model
    detector.audio = type("Audio", (), {"open": lambda self, **_: mic})()
    detector.spotter = type("Spotter", (), {"create_stream": lambda self: None})()
    detector.heard = lambda listening, samples: False
    assert detector.wait() is None
    assert mic.closed


def test_muted_words_are_never_sent_to_google(monkeypatch):
    class FakeMicrophone:
        def __enter__(self):
            self.stream = type("Stream", (), {"read": lambda self, size: b"sound"})()
            return self
        def __exit__(self, *_): pass

    def record(mic, **_):
        assert mic.stream.read(10) == b"sound"
        status.muted.set()  # you mute halfway through a sentence
        assert mic.stream.read(10) == b""  # the recording ends at once
        return "half a sentence"

    sent = []
    monkeypatch.setattr(stt.sr, "Microphone", FakeMicrophone)
    monkeypatch.setattr(stt.recognizer, "listen", record)
    monkeypatch.setattr(stt, "to_text", sent.append)
    assert stt.listen() is None
    assert sent == []


def test_wake_word_heard_just_before_muting_is_dropped(monkeypatch):
    def wait(on_heard):
        status.muted.set()
        return b"a question"
    monkeypatch.setattr(assistant, "question_in", lambda recording: pytest.fail("it was muted"))
    assert assistant.wait_for_wake_word(type("Detector", (), {"wait": staticmethod(wait)})) is None


def test_the_mic_is_closed_while_muted(monkeypatch):
    status.muted.set()
    steps = []
    speaker = type("Speaker", (), {"set_mic": lambda self, on: steps.append(on)})()
    monkeypatch.setattr(assistant.time, "sleep", lambda _: status.muted.clear())  # you unmute
    assistant.wait_until_unmuted(speaker)
    assert steps == [False, True]


# ----- Starting with Windows -----

def test_start_with_windows_on_and_off(test_registry):
    assert not startup.starts_with_windows()
    startup.start_with_windows(True)
    assert startup.starts_with_windows()
    startup.start_with_windows(False)
    assert not startup.starts_with_windows()
    startup.start_with_windows(False)  # off twice is fine


def test_the_command_has_no_window_and_works_with_spaces():
    command = startup.start_command()
    assert command.count('"') == 4
    assert "pythonw.exe" in command and command.endswith('assistant.py"')


def test_switched_off_in_task_manager(test_registry):
    startup.start_with_windows(True)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, startup.TASK_MANAGER_KEY) as key:
        winreg.SetValueEx(key, startup.NAME, 0, winreg.REG_BINARY, bytes([3] + [0] * 11))
    assert not startup.starts_with_windows()
    startup.start_with_windows(True)  # ticking it again wins over Task Manager's "off"
    assert startup.starts_with_windows()


def test_only_one_homeboy():
    name = "HomeboyTestOnly"
    assert not startup.already_running(name)
    first = startup._mutex  # the first one keeps running
    assert startup.already_running(name)
    assert first
