"""Tests for the parts of assistant.py that don't need a mic or speakers. Run with:  uv run pytest"""
import threading
from datetime import datetime

import pytest

import assistant
from homeboy.router import Command
from homeboy.tools import base, reminders


class SilentSpeaker:
    """Stands in for the real speaker: remembers what it would have said."""
    def __init__(self):
        self.said = []

    def say_and_wait(self, text):
        self.said.append(text)


@pytest.fixture(autouse=True)
def pretend():
    base.PRETEND = True
    yield
    reminders.cancel_reminders("reminder", every=True)


@pytest.mark.parametrize("reply", ["in 10 minutes", "10 minutes", "half an hour", "5 pm", "5:30 pm", "7 am"])
def test_short_answers_to_when(reply):
    # "remind me to call mom" -> "When should I remind you?" -> reply
    command = Command("reminder_set", {"text": "remind me to call mom"})
    result = assistant.answer_the_question(command, reply)
    assert result.say.startswith("Okay, I'll remind you")
    assert result.say.endswith("to call mom.")


def test_set_a_timer_then_ten_minutes():
    result = assistant.answer_the_question(Command("reminder_set", {"text": "set a timer"}), "10 minutes")
    assert result.say == "Timer set, done in 10 minutes."


def test_nonsense_answer_gives_up():
    result = assistant.answer_the_question(Command("reminder_set", {"text": "remind me to call mom"}), "banana")
    assert result.say.startswith("Sorry, I still didn't get that")
    assert reminders.list_reminders().say == "You don't have any timers or reminders."


def test_bell_waits_while_busy_and_rings_between_turns(monkeypatch):
    monkeypatch.setattr(assistant.winsound, "Beep", lambda frequency, duration: None)
    speaker = SilentSpeaker()
    bell = assistant.ReminderBell(speaker)

    bell.on_due("Hey, reminder: one.")       # Homeboy is busy: it must wait
    assert speaker.said == []
    bell.ring()                              # between turns
    assert speaker.said == ["Hey, reminder: one."]

    bell.safe_now.set()                      # asleep: said right away
    bell.on_due("Hey, reminder: two.")
    assert speaker.said[-1] == "Hey, reminder: two."


def test_bell_rechecks_safety_after_getting_the_lock(monkeypatch):
    # The moment between "is it safe?" and actually speaking: if Homeboy
    # started listening in between, the reminder must wait.
    monkeypatch.setattr(assistant.winsound, "Beep", lambda frequency, duration: None)
    speaker = SilentSpeaker()
    bell = assistant.ReminderBell(speaker)
    bell.waiting.put("Hey, reminder: wait.")
    bell.safe_now.clear()                    # Homeboy just started listening
    bell.ring(only_if_safe=True)
    assert speaker.said == []
    assert not bell.waiting.empty()
