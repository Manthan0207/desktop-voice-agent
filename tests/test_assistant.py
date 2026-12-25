"""Tests for the parts of assistant.py that don't need a mic or speakers. Run with:  uv run pytest"""
import logging
import sys
import threading
from datetime import datetime

import pytest

import assistant
from homeboy import chat_search, chats
from homeboy.router import Command
from homeboy.tools import base, reminders


class SilentSpeaker:
    """Stands in for the real speaker: remembers what it would have said."""
    def __init__(self):
        self.said = []

    def say_and_wait(self, text):
        self.said.append(text)


@pytest.fixture(autouse=True)
def pretend(monkeypatch):
    base.PRETEND = True
    # No real clock-checker: it would keep running into later test files and set
    # off their reminders, which use a fixed date in the past (a flaky failure we saw).
    monkeypatch.setattr(reminders, "_start_watcher", lambda: None)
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


def test_voice_flow_replace_a_memory():
    # "remember my wifi is netgear" -> "Should I replace it?" -> "yes"
    from homeboy.tools import memory
    memory.forget_all()
    memory.save_memory("my wifi network is homenet")

    speaker = SilentSpeaker()
    command = Command("memory_save", {"fact": "my wifi network is netgear"})
    answer, _ = assistant.use_tool(command, [], speaker, hear=lambda **_: "yes")

    assert speaker.said == ["I remember that your wifi network is homenet. Should I replace it?",
                            "Done. Now I remember that your wifi network is netgear."]
    assert [m["text"] for m in memory.all_memories()] == ["my wifi network is netgear"]
    memory.forget_all()


def test_forget_everything_asks_first():
    from homeboy.tools import memory
    memory.forget_all()
    memory.save_memory("i like tea")

    speaker = SilentSpeaker()
    assistant.use_tool(Command("memory_forget_all"), [], speaker, hear=lambda **_: "no")
    assert speaker.said == ["Forget everything I remember about you?", "Okay, I won't."]
    assert len(memory.all_memories()) == 1
    memory.forget_all()


# ----- Commands the LLM picks -----

def test_llm_picks_are_asked_first(monkeypatch):
    monkeypatch.setattr(assistant.storage, "get_setting", lambda name, default=None: False)
    command = assistant.command_from_llm({"name": "open", "args": {"name": "spotify"}})
    assert command.tool == "open" and command.details == {"name": "spotify"}
    assert command.unsure


def test_the_llm_may_look_in_old_chats_without_asking(monkeypatch):
    monkeypatch.setattr(assistant.storage, "get_setting", lambda name, default=None: False)
    chats.start_new()
    speaker = SilentSpeaker()
    command = assistant.command_from_llm({"name": "chat_find", "args": {"about": "submarines"}})
    assistant.use_tool(command, [], speaker, hear=lambda **_: "no")
    assert speaker.said[0].startswith("I couldn't find")  # it searched right away


def test_earlier_in_this_chat_goes_to_the_llm(monkeypatch):
    monkeypatch.setattr(assistant, "answer_out_loud", lambda history, speaker, facts="", picked=None: ("Sea View.", ""))
    chats.start_new()
    chats.save_turn("a good hotel in goa?", "Sea View.")
    speaker = SilentSpeaker()
    assistant.have_conversation("what was the hotel you mentioned earlier", speaker, "homeboy", greet=False,
                                hear=lambda **_: None, typed=True)
    assert speaker.said == []  # no "I couldn't find"
    assert chats.for_llm()[-1] == ("assistant", "Sea View.")


def test_llm_picks_can_be_trusted_if_switched_on(monkeypatch):
    monkeypatch.setattr(assistant.storage, "get_setting", lambda name, default=None: True)
    assert not assistant.command_from_llm({"name": "open", "args": {"name": "spotify"}}).unsure


def test_llm_picks_that_dont_fit_are_dropped():
    assert assistant.command_from_llm({"name": "open", "args": {}}) is None                 # input missing
    assert assistant.command_from_llm({"name": "open", "args": {"app": "x"}}) is None       # wrong input
    assert assistant.command_from_llm({"name": "delete_files", "args": {}}) is None         # no such tool


def test_cancelling_all_always_asks_even_when_trusted(monkeypatch):
    monkeypatch.setattr(assistant.storage, "get_setting", lambda name, default=None: True)
    speaker = SilentSpeaker()
    command = assistant.command_from_llm({"name": "reminder_cancel", "args": {"kind": "timer", "every": True}})
    assistant.use_tool(command, [], speaker, hear=lambda **_: "no")
    assert speaker.said == ["Cancel your timers?", "Okay, I won't."]


def test_the_question_says_the_exact_action():
    speaker = SilentSpeaker()
    command = assistant.command_from_llm({"name": "mute", "args": {"on": True}})
    assistant.use_tool(command, [], speaker, hear=lambda **_: "no")
    assert speaker.said[0] == "Turn mute on?"


def test_conversation_llm_pick_then_yes(monkeypatch):
    # "skip this one" -> no rule -> the LLM picks the next key -> "Press the next key?" -> "yes"
    def fake_answer(history, speaker, facts="", picked=None):
        if picked is not None:
            picked.append({"name": "media", "args": {"button": "next"}})
        return "", ""
    monkeypatch.setattr(assistant, "answer_out_loud", fake_answer)
    monkeypatch.setattr(assistant, "understand", lambda said: None)
    base.done.clear()
    replies = iter(["yes", None])  # then silence, so the conversation ends
    speaker = SilentSpeaker()
    assistant.have_conversation("skip this one", speaker, "homeboy", greet=False,
                                hear=lambda **_: next(replies), typed=True)
    assert speaker.said[0] == "Press the next key?"
    assert len(base.done) == 1  # the key was pressed (in pretend mode)


def test_conversation_llm_pick_then_no_just_answers(monkeypatch):
    calls = []
    def fake_answer(history, speaker, facts="", picked=None):
        calls.append("with tools" if picked is not None else "no tools")
        if picked is not None:
            picked.append({"name": "search", "args": {"query": "capital of france"}})
        return "Paris.", ""
    monkeypatch.setattr(assistant, "answer_out_loud", fake_answer)
    monkeypatch.setattr(assistant, "understand", lambda said: None)
    replies = iter(["no", None])
    speaker = SilentSpeaker()
    chats.start_new()
    assistant.have_conversation("what's the capital of france", speaker, "homeboy", greet=False,
                                hear=lambda **_: next(replies), typed=True)
    assert calls == ["with tools", "no tools"]   # asked, you said no, so it just answered
    assert chats.for_llm() == [("user", "what's the capital of france"), ("assistant", "Paris.")]


def test_cancel_without_saying_how_many_asks_first(monkeypatch):
    # The LLM said {"kind": "timer"} and left out "every". The tool's default is
    # "all of them", so that must be treated as risky too.
    monkeypatch.setattr(assistant.storage, "get_setting", lambda name, default=None: True)
    speaker = SilentSpeaker()
    command = assistant.command_from_llm({"name": "reminder_cancel", "args": {"kind": "timer"}})
    assistant.use_tool(command, [], speaker, hear=lambda **_: "no")
    assert speaker.said == ["Cancel your timers?", "Okay, I won't."]


def test_log_files_roll_over_and_old_ones_are_deleted(monkeypatch, tmp_path):
    root, log = logging.getLogger(), logging.getLogger("homeboy")
    root_level, log_level = root.level, log.level
    monkeypatch.setattr(root, "handlers", [])
    monkeypatch.setattr(assistant.config, "LOG_FILE", tmp_path / "homeboy.log")
    monkeypatch.setattr(assistant.config, "LOG_FILE_SIZE", 500)
    monkeypatch.setattr(assistant, "run", lambda typing: [log.info("line %d", n) for n in range(200)])
    monkeypatch.setattr(sys, "argv", ["assistant.py", "--type"])
    try:
        assistant.main()
        assert sorted(f.name for f in tmp_path.iterdir()) == [
            "homeboy.log", "homeboy.log.1", "homeboy.log.2", "homeboy.log.3"]
        assert "line 199" in (tmp_path / "homeboy.log").read_text()  # the newest is in homeboy.log
    finally:
        for handler in root.handlers:
            handler.close()
        root.setLevel(root_level)
        log.setLevel(log_level)


def test_asking_about_an_old_chat_stays_in_this_one(monkeypatch):
    monkeypatch.setattr(chat_search, "_numbers_for", lambda texts: None)  # no Ollama in the tests
    chats.delete([chat["number"] for chat in chats.all_chats()])
    chats.start_new()
    chats.save_turn("help me plan a trip to goa", "Sure, how many days?")
    goa = chats.current.number
    chats.start_new()
    seen = {}
    def fake_answer(history, speaker, facts="", picked=None):
        seen["facts"] = facts
        return "Yes, we were planning your Goa trip.", ""
    monkeypatch.setattr(assistant, "answer_out_loud", fake_answer)
    assistant.have_conversation("what did we say about the goa trip", SilentSpeaker(), "homeboy",
                                greet=False, hear=lambda **_: None, typed=True)
    assert "how many days" in seen["facts"]
    assert chats.current.number != goa and len(chats.messages_of(goa)) == 2  # the old one is untouched
    assert chats.for_llm()[-1] == ("assistant", "Yes, we were planning your Goa trip.")

    # "Do you remember..." goes on with the old chat, so this question belongs there.
    assistant.have_conversation("do you remember the goa trip we were planning", SilentSpeaker(), "homeboy",
                                greet=False, hear=lambda **_: None, typed=True)
    assert chats.current.number == goa and len(chats.messages_of(goa)) == 4


def test_new_chat_by_voice(monkeypatch):
    chats.start_new()
    chats.save_turn("hi", "Hello!")
    before = len(chats.all_chats())
    speaker = SilentSpeaker()
    assistant.have_conversation("start a new chat", speaker, "homeboy", greet=False,
                                hear=lambda **_: None, typed=True)
    assert speaker.said == ["Okay, new chat. What's up?"]
    assert chats.for_llm() == []
    assert len(chats.all_chats()) == before  # saying "new chat" doesn't leave an empty one behind
