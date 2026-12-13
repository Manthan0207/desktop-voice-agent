"""Check what the user said: did they call Homeboy? Did they say goodbye?"""
import re

from homeboy import config


def simplify(text: str) -> str:
    """Make text easy to compare: lowercase, letters only.

    "Home-boy, what's up?" -> "homeboy  what's up"
    """
    text = text.lower().replace("-", "")
    text = re.sub(r"[^a-z' ]", " ", text)  # anything that isn't a letter becomes a space
    return text.strip()


def find_wake_word(heard: str) -> str | None:
    """Look for the wake word in what was heard.

    Returns:
        None if the wake word isn't there (they weren't talking to Homeboy),
        otherwise whatever they said after it ("" if nothing).

    Example: "hey homeboy what time is it" -> "what time is it"
    """
    text = simplify(heard)
    match = re.search(config.WAKE_WORD_PATTERN, text)
    if match is None:
        return None
    return text[match.end():].strip()


def is_goodbye(said: str) -> bool:
    """True if the user wants Homeboy to go back to sleep."""
    text = simplify(said)

    # Long sentences are real questions, even if they contain "bye"
    # (like "how do you say bye bye in french").
    if len(text.split()) > 5:
        return False

    for phrase in config.SLEEP_PHRASES:
        # \b means "word boundary", so "bye" doesn't match inside "byelaw".
        if re.search(rf"\b{re.escape(phrase)}\b", text):
            return True
    return False
