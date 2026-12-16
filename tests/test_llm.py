"""Tests for llm.py that don't need the LLM. Run with:  uv run pytest"""
import pytest

from homeboy.llm import SENTENCE_END, build_messages


def split(text: str) -> list[str]:
    return [part for part in SENTENCE_END.split(text) if part]


@pytest.mark.parametrize("text, sentences", [
    ("Hi there. How are you?", ["Hi there.", "How are you?"]),
    ("It costs 3.5 dollars. Cheap!", ["It costs 3.5 dollars.", "Cheap!"]),
    ("Talks about U.S. tariffs on India.", ["Talks about U.S. tariffs on India."]),
    ("Dr. Smith is here. Mr. Lee too.", ["Dr. Smith is here.", "Mr. Lee too."]),
    ("Line one\nLine two", ["Line one", "Line two"]),
])
def test_sentence_split(text, sentences):
    assert split(text) == sentences


def test_facts_go_with_the_last_question_only():
    history = [("user", "hi"), ("assistant", "Hey!"), ("user", "will it rain?")]
    messages = build_messages(history, facts="Tomorrow: 0 percent chance of rain.")
    assert "0 percent chance of rain" in messages[-1].content
    assert messages[-1].content.startswith("will it rain?")
    assert all("chance of rain" not in m.content for m in messages[:-1])
    assert history[-1] == ("user", "will it rain?")  # the history itself is unchanged


def test_no_facts_no_change():
    messages = build_messages([("user", "tell me a joke")])
    assert messages[-1].content == "tell me a joke"
