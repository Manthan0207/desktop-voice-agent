"""Tests for phrases.py. Run with:  uv run pytest"""
import pytest

from homeboy.phrases import find_wake_word, is_goodbye, is_yes


@pytest.mark.parametrize("heard, after", [
    ("hey homeboy what time is it", "what time is it"),
    ("Homeboy, set a timer for 5 minutes", "set a timer for 5 minutes"),  # keeps the number
    ("home boy open github.com", "open github.com"),                      # keeps the dot
    ("Home-boy remind me at 5:30 p.m.", "remind me at 5:30 p.m"),
    ("homie", ""),
    ("homeboy", ""),
])
def test_wake_word_keeps_what_follows(heard, after):
    assert find_wake_word(heard) == after


@pytest.mark.parametrize("heard", ["i went home today", "hello there", "the boy came home"])
def test_no_wake_word(heard):
    assert find_wake_word(heard) is None


@pytest.mark.parametrize("said", ["yes", "yeah sure", "Yes please.", "go ahead", "ok do it", "haan"])
def test_yes(said):
    assert is_yes(said)


@pytest.mark.parametrize("said", [
    None, "", "no", "nope", "yes but wait", "not now", "don't", "cancel that",
    "what", "maybe", "yes I think we should go ahead with it but not right now",
])
def test_anything_unclear_is_no(said):
    assert not is_yes(said)


@pytest.mark.parametrize("said, goodbye", [
    ("bye", True), ("ok that's all", True), ("go to sleep", True),
    ("how do you say bye bye in french", False), ("what time is it", False),
])
def test_goodbye(said, goodbye):
    assert is_goodbye(said) == goodbye
