"""Small pieces every tool uses.

Result: what a tool hands back.
act():  every real action (open an app, press a key, change the volume) goes
        through here, so it's always logged, and tests can switch it off.
"""
import logging
import re
from dataclasses import dataclass

import psycopg

from homeboy import storage

log = logging.getLogger("homeboy")

# Tests set this to True: actions are written into `done` instead of really happening.
PRETEND = False
done: list[str] = []


@dataclass
class Result:
    """What a tool hands back after running.

    say:   a short line to say out loud ("Opening Spotify."), or "".
    facts: information for the LLM to turn into a spoken answer (weather,
           search results), or "".
    needs_answer: `say` is a question ("When should I remind you?"). Homeboy
           listens for the answer and runs the tool again, with the answer
           added to its "text" detail.
    Nothing at all means: no tool needed after all, let the LLM answer.
    """
    say: str = ""
    facts: str = ""
    needs_answer: bool = False


# Words that look like a secret. We never keep those as plain text.
SECRET = re.compile(
    r"\b(?:passwords?|passcodes?|pins?|otps?|cvv|card numbers?|credit cards?|debit cards?|"
    r"bank account|account numbers?|aadhaar|aadhar|pan numbers?|security code)\b|"
    r"\d(?:[ -]?\d){11,}"  # 12 or more digits in a row, like a card number
)


def looks_secret(text: str) -> bool:
    return bool(SECRET.search(text.lower()))


def may_log_words() -> bool:
    """Did the user allow their words in the log? A switch on the Settings page, off at first."""
    try:
        return storage.get_setting("log_what_you_say", False)
    except psycopg.Error:
        return False  # we can't ask the database, so no


def private(words) -> str:
    """For the log: something that contains the user's words, hidden unless they allow it."""
    if not may_log_words() or looks_secret(str(words)):
        return "(hidden)"
    return str(words)


def act(description: str, action) -> None:
    """Do a real action on the PC, and log it.

    description: what's being done, in words (for the log and for tests).
    action:      a function with no arguments that does it.
    """
    log.info("action: %s", private(description))
    if PRETEND:
        done.append(description)
        return
    action()
