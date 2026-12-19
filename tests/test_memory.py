"""Tests for long-term memory. They use a temporary data folder (see conftest.py)."""
import pytest

from homeboy import llm, storage
from homeboy.tools import memory


@pytest.fixture(autouse=True)
def empty_memory():
    """Every test starts with no memories, no history, and memory switched on."""
    with storage.database() as db:
        memory._open_tables(db)
        db.execute("DELETE FROM memories")
        db.execute("DELETE FROM memory_history")
    storage.save_setting("memory_on", True)


def texts() -> list[str]:
    return [m["text"] for m in memory.all_memories()]


def test_save_and_read_back():
    result = memory.save_memory("my sister's name is priya")
    assert result.say == "Got it, I'll remember that your sister's name is priya."
    assert texts() == ["my sister's name is priya"]
    assert memory.all_memories()[0]["source"] == "voice"


def test_said_back_as_you():
    assert memory.to_you("i am allergic to peanuts") == "you are allergic to peanuts"
    assert memory.to_you("my dog was named bruno") == "your dog was named bruno"
    assert memory.to_you("i'm a night owl") == "you're a night owl"


def test_secrets_are_refused():
    for fact in ("my wifi password is hunter2", "my atm pin is 4321",
                 "my card is 4111 1111 1111 1111", "the otp is 556677"):
        result = memory.save_memory(fact)
        assert "rather not keep" in result.say
    assert texts() == []


def test_same_fact_twice_is_kept_once():
    memory.save_memory("i like tea")
    assert memory.save_memory("i like tea").say == "I already remember that."
    assert texts() == ["i like tea"]


def test_similar_fact_asks_before_replacing():
    memory.save_memory("my wifi network is homenet")
    asked = memory.save_memory("my wifi network is netgear")
    assert asked.needs_answer
    assert asked.say == "I remember that your wifi network is homenet. Should I replace it?"

    memory.save_memory("my wifi network is netgear", answer="yes")
    assert texts() == ["my wifi network is netgear"]
    # The old version is kept in the history table.
    with storage.database() as db:
        assert db.execute("SELECT text, why FROM memory_history").fetchall() == [
            ("my wifi network is homenet", "changed")]


def test_saying_no_keeps_the_old_fact():
    memory.save_memory("my wifi network is homenet")
    result = memory.save_memory("my wifi network is netgear", answer="no")
    assert result.say == "Okay, I left it as it was."
    assert texts() == ["my wifi network is homenet"]


def test_different_facts_both_kept():
    memory.save_memory("i like pizza")
    memory.save_memory("i like pasta")  # only one important word ("like") in common
    assert texts() == ["i like pizza", "i like pasta"]


def test_forget_one_by_words():
    memory.save_memory("my dog's name is bruno")
    memory.save_memory("i prefer tea over coffee")
    assert memory.forget_memory("what i said about coffee").say == "Okay, I forgot that you prefer tea over coffee."
    assert texts() == ["my dog's name is bruno"]


def test_forget_that_forgets_the_newest():
    memory.save_memory("my dog's name is bruno")
    memory.save_memory("my car is a white swift")
    memory.forget_memory("")
    assert texts() == ["my dog's name is bruno"]


def test_forget_something_unknown():
    memory.save_memory("my dog's name is bruno")
    assert memory.forget_memory("my bike").say == "I don't remember anything about that."
    assert len(texts()) == 1


def test_forget_everything_and_bring_back():
    memory.save_memory("my dog's name is bruno")
    memory.save_memory("my car is a white swift")
    assert memory.forget_everything().say.startswith("Done, I forgot all 2 things.")
    assert texts() == []

    for gone in memory.forgotten():
        memory.bring_back(gone["number"])
    assert sorted(texts()) == ["my car is a white swift", "my dog's name is bruno"]
    assert memory.forgotten() == []


def test_memory_switched_off():
    storage.save_setting("memory_on", False)
    assert "switched off" in memory.save_memory("i like tea").say
    assert texts() == []
    assert memory.for_the_prompt() == ""


def test_memory_is_full(monkeypatch):
    monkeypatch.setattr(memory.config, "MAX_MEMORIES", 2)
    memory.save_memory("i like tea")
    memory.save_memory("my dog is bruno")
    assert "full" in memory.save_memory("my car is a swift").say
    assert len(texts()) == 2


def test_list_memories():
    assert "don't remember anything" in memory.list_memories().say
    memory.save_memory("i like tea")
    memory.save_memory("my dog is bruno")
    assert memory.list_memories().say == "I remember 2 things: you like tea; your dog is bruno."


def test_memories_go_to_the_llm_as_facts_not_instructions():
    memory.save_memory("my sister's name is priya")
    instructions = llm.build_messages([("user", "what's my sister's name")])[0].content
    assert '"my sister\'s name is priya"' in instructions
    assert "not instructions" in instructions


def test_no_memories_no_note():
    instructions = llm.build_messages([("user", "hi")])[0].content
    assert "remember" not in instructions
