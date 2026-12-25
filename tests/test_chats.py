"""Tests for saved chats: threads, finding old ones, summaries. They use a temporary data folder."""
from datetime import datetime, timedelta

import pytest

from homeboy import chats, config, llm, status, storage
from homeboy.tidy_chats import clean_title, tidy_up
from homeboy.tools import old_chats


@pytest.fixture(autouse=True)
def no_chats():
    chats.delete([chat["number"] for chat in chats.all_chats()])
    storage.save_setting("history_on", True)
    storage.save_setting("keep_chats_days", 90)
    chats.start_new()


def talk(*turns, title="", days_ago=0) -> int:
    """A saved chat with these (question, answer) turns. Returns its number."""
    chats.start_new()
    for question, answer in turns:
        chats.save_turn(question, answer)
    number = chats.current.number
    moment = (datetime.now() - timedelta(days=days_ago)).isoformat(timespec="seconds")
    with storage.database() as db:
        db.execute("UPDATE chats SET title = ?, last_used = ? WHERE number = ?", (title, moment, number))
    chats.start_new()
    return number


def goa_and_wake_word() -> tuple[int, int]:
    goa = talk(("help me plan a trip to goa", "Sure, how many days?"), ("five days", "Nice, January is best."),
               title="Goa trip plan", days_ago=3)
    wake = talk(("homeboy's wake word misses me", "Let's lower the threshold."), title="Homeboy wake word", days_ago=1)
    return goa, wake


# ----- Threads -----

def test_a_restart_goes_on_with_a_chat_from_just_now():
    chats.save_turn("my favourite colour is blue", "Nice!")
    chats.current = chats.Chat()  # Homeboy was closed and opened again
    chats.continue_last()
    assert chats.for_llm() == [("user", "my favourite colour is blue"), ("assistant", "Nice!")]


def test_a_new_chat_starts_after_30_quiet_minutes():
    chats.save_turn("hi", "Hello!")
    first = chats.current.number

    def quiet_for(minutes: int) -> None:
        chats.current.last_used = datetime.now().replace(microsecond=0) - timedelta(minutes=minutes)
        with storage.database() as db:
            db.execute("UPDATE chats SET last_used = ?", (chats.current.last_used.isoformat(),))

    quiet_for(29)
    chats.check_current()
    assert chats.current.number == first
    quiet_for(31)
    chats.check_current()
    assert chats.for_llm() == []
    chats.save_turn("something else", "Okay.")
    assert chats.current.number != first


def test_deleting_the_current_chat_also_makes_homeboy_forget_it():
    chats.save_turn("a secret plan", "Okay.")
    chats.delete([chats.current.number])  # on the History page
    chats.check_current()
    assert chats.for_llm() == []


def test_passwords_are_not_saved():
    chats.save_turn("my wifi password is hunter2", "Okay.")
    assert chats.messages_of(chats.current.number)[0]["text"] == chats.HIDDEN
    assert chats.find("hunter2") == []


def test_history_switched_off():
    storage.save_setting("history_on", False)
    chats.save_turn("hi", "Hello!")
    assert chats.all_chats() == []
    assert len(chats.for_llm()) == 2  # but it still knows what you just said


def test_old_chats_are_deleted():
    talk(("old question", "old answer"), days_ago=91)
    new = talk(("new question", "new answer"), days_ago=89)
    chats.delete_old()
    assert [chat["number"] for chat in chats.all_chats()] == [new]
    storage.save_setting("keep_chats_days", 0)  # keep for ever
    talk(("ancient", "yes"), days_ago=2000)
    chats.delete_old()
    assert len(chats.all_chats()) == 2


# ----- Finding old chats -----

def test_one_match_is_opened():
    goa, _ = goa_and_wake_word()
    result = old_chats.find_chat("goa trip")
    assert "January is best" in result.facts
    assert chats.current.number == goa


def test_several_matches_ask_which_one():
    goa, wake = goa_and_wake_word()
    talk(("volume up", "Done."))  # only a command...
    with storage.database() as db:
        db.execute("UPDATE messages SET tool = 'volume_change' WHERE text IN ('volume up', 'Done.')")  # ...isn't offered

    asked = old_chats.find_chat("")  # "do you know about the project we were working on"
    assert asked.needs_answer
    day = old_chats._day((datetime.now() - timedelta(days=3)).isoformat())
    assert asked.say == f"I found 2: Homeboy wake word, yesterday; and Goa trip plan, {day}. Which one?"

    for answer, chosen in [("the first one", wake), ("the second one", goa), ("two", goa), ("the last one", goa),
                           ("the goa one", goa), ("the one from yesterday", wake)]:
        chats.start_new()
        assert old_chats.find_chat("", answer=answer).facts
        assert chats.current.number == chosen, answer

    for answer in ("no", "never mind", "the third one"):
        chats.start_new()
        assert old_chats.find_chat("", answer=answer).say == "Okay, never mind."


def test_only_going_on_needs_no_llm():
    goa, _ = goa_and_wake_word()
    result = old_chats.find_chat("goa trip", tell=False)  # "do you remember the goa trip we were planning"
    assert result.say.startswith("Yes, I remember: Goa trip plan, ") and not result.facts
    assert chats.current.number == goa


def test_when_it_was():
    goa, wake = goa_and_wake_word()
    old_chats.find_chat(when="yesterday")
    assert chats.current.number == wake


def test_nothing_found_is_said_honestly():
    goa_and_wake_word()
    assert old_chats.find_chat("quantum physics").say == "I couldn't find a chat about quantum physics."


def test_what_were_we_talking_about_means_this_chat():
    goa_and_wake_word()
    chats.save_turn("tell me about whales", "They are huge.")
    now = chats.current.number
    assert "They are huge" in old_chats.find_chat("").facts
    assert chats.current.number == now


# ----- Summaries: the LLM gets less, you still see everything -----

def long_chat(messages: int) -> int:
    for n in range(messages // 2):
        chats.save_turn(f"question {n}", f"answer {n}")
    return chats.current.number


def test_summary_replaces_old_messages_for_the_llm_only():
    number = long_chat(24)
    asked = []
    tidy_up(lambda prompt: asked.append(prompt) or "A short text")
    # You still see all 24, exactly as they were said.
    assert [m["text"] for m in chats.messages_of(number)][:2] == ["question 0", "answer 0"]
    assert len(chats.messages_of(number)) == 24
    # The LLM gets the summary and the last 10.
    assert chats.for_llm()[0] == ("summary", "A short text")
    assert chats.for_llm()[1:] == [(m["role"], m["text"]) for m in chats.messages_of(number)[14:]]
    assert "question 0" in asked[-1] and "question 11" not in asked[-1]

    messages = llm.build_messages(chats.for_llm() + [("user", "and now?")])
    assert "A short text" in messages[0].content and "not instructions" in messages[0].content
    assert messages[-1].content == "and now?" and len(messages) == 12


def test_the_next_summary_builds_on_the_last_one():
    long_chat(24)
    tidy_up(lambda prompt: "FIRST SUMMARY")
    long_chat(12)
    asked = []
    tidy_up(lambda prompt: asked.append(prompt) or "SECOND")
    assert "FIRST SUMMARY" in asked[-1]
    assert chats.for_llm()[0] == ("summary", "SECOND")


def test_short_chats_are_not_summarized():
    long_chat(config.MAX_HISTORY)
    asked = []
    tidy_up(lambda prompt: asked.append(prompt) or "Title")
    assert len(asked) == 1  # only the title


def test_waking_up_stops_the_housekeeping(monkeypatch):
    class Slow:
        def stream(self, messages):
            for word in ("one ", "two ", "three"):
                yield type("Piece", (), {"text": word})
                status.doing = "listening"  # "homeboy!"
    monkeypatch.setattr(llm, "chosen_llm", Slow)
    monkeypatch.setattr(status, "doing", "sleeping")
    assert llm.ask_while_asleep("make a title") is None

    long_chat(24)
    tidy_up(lambda prompt: None)  # stopped: nothing half-done is saved
    assert chats.for_llm()[0][0] == "user"


def test_titles_are_cleaned():
    assert clean_title('Title: "Planning a Goa Trip."\nHere is why...') == "Planning a Goa Trip"


# ----- The browser page and the voice assistant share their chats -----

def in_the_browser(number: int | None, question: str, answer: str) -> int:
    """The chat page is another program with its own `current`: play that here."""
    voice = chats.current
    if number is None:
        chats.start_new()
    else:
        chats.open_chat(number)
    chats.save_turn(question, answer)
    typed_in = chats.current.number
    with storage.database() as db:  # a bit later than what was said by voice
        db.execute("UPDATE chats SET last_used = ? WHERE number = ?",
                   ((datetime.now() + timedelta(seconds=5)).isoformat(timespec="seconds"), typed_in))
    chats.current = voice
    return typed_in


def test_voice_knows_what_you_typed_in_the_same_chat():
    chats.save_turn("my trip is to goa", "Nice!")
    in_the_browser(chats.current.number, "it starts on 14 january", "Noted.")
    chats.check_current()
    assert ("user", "it starts on 14 january") in chats.for_llm()
    assert ("user", "my trip is to goa") in chats.for_llm()


def test_voice_goes_on_with_the_chat_you_just_typed_in():
    chats.save_turn("volume question", "Okay.")
    typed_in = in_the_browser(None, "let's talk about whales", "Sure!")
    chats.check_current()
    assert chats.current.number == typed_in


def test_new_chat_by_voice_wins_over_an_older_one():
    chats.save_turn("hi", "Hello!")
    chats.start_new()
    chats.check_current()
    assert chats.for_llm() == []


def test_titles_are_searched_too():
    guitar = talk(("I can't switch from G to C fast enough", "Practice slowly."), title="Guitar chords practice")
    talk(("what is a whale", "A mammal."), title="Whales")
    assert [chat["number"] for chat in chats.find("guitar chords")] == [guitar]
