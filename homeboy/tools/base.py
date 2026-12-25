"""Small pieces every tool uses.

Result: what a tool hands back.
act():  every real action (open an app, press a key, change the volume) goes
        through here, so it's always logged, and tests can switch it off.
"""
import logging
from dataclasses import dataclass

from homeboy import config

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
    """
    say: str = ""
    facts: str = ""
    needs_answer: bool = False


def private(words) -> str:
    """For the log: something that contains the user's words, hidden unless they allow it."""
    return str(words) if config.LOG_WHAT_YOU_SAY else "(hidden)"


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
