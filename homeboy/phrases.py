"""Check what the user said: did they call Homeboy? Did they say goodbye? Was that a yes?"""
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

    Example: "hey homeboy, set a timer for 5 minutes" -> "set a timer for 5 minutes"

    The part after the wake word is returned as it was said, with its numbers
    and dots, because tools need them ("5 minutes", "github.com").
    """
    text = heard.lower().replace("home-boy", "homeboy")
    match = re.search(config.WAKE_WORD_PATTERN, text)
    if match is None:
        return None
    return text[match.end():].strip(" ,.!?")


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


YES = re.compile(
    r"\b(?:yes|yeah|yep|yup|sure|ok|okay|go ahead|do it|please do|of course|"
    r"correct|right|absolutely|definitely|haan|han)\b"
)
# Any of these makes it not a yes, even next to a yes word ("yes, but wait").
NOT_YES = re.compile(r"\b(?:no|nope|nah|not|don't|dont|stop|cancel|wait|never|but)\b")


def is_yes(said: str | None) -> bool:
    """True only if the answer to "should I go ahead?" was clearly yes.

    Silence, mumbling, "no", or anything unclear counts as no. Safer to not do
    something than to do it by mistake.
    """
    if not said:
        return False
    text = simplify(said)
    return len(text.split()) <= 5 and bool(YES.search(text)) and not NOT_YES.search(text)
