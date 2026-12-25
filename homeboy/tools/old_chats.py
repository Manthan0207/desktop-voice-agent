"""Voice commands for chats: start a new one, or find an old one.

    "new chat"                                        -> the next question starts fresh
    "do you know about the project we were working on" -> finds that chat and goes on with it
    "what did we decide about the wake word"          -> answers from that chat, but stays in this one

If several chats fit, Homeboy asks which one. By voice it names three at most
(nobody remembers a longer list); the History page shows them all.
"""
import re
from datetime import datetime, timedelta

from homeboy import chats
from homeboy.phrases import is_yes
from homeboy.tools.base import Result

# "yesterday" -> from how many days ago, until how many days ago.
WHEN = {"today": (0, 0), "yesterday": (1, 1), "last week": (1, 14), "last month": (1, 62)}

WHICH = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2,
         "one": 0, "1": 0, "two": 1, "2": 1, "three": 2, "3": 2}


def new_chat() -> Result:
    chats.start_new()
    return Result(say="Okay, new chat. What's up?")


def find_chat(about: str = "", when: str = "", tell: bool = True, answer: str | None = None) -> Result:
    """Find an old chat, to answer from it or to go on with it.

    about:  what it was about ("goa trip"), or "" for the latest ones.
    when:   "yesterday", "last week"... or "". "earlier" can be in this chat or an old one: this one goes first.
    tell:   True if they want to know something from it ("what did we decide about..."). You stay in this chat.
            False if they want to go on with it ("do you know about..."). It becomes the current chat.
    answer: what the user said when we asked which one.
    """
    if when == "earlier":
        if chats.current.messages and _mentions(about, [text for _, text in chats.current.messages[-10:]]):
            old = [chat for chat in chats.find(about) if chat["number"] != chats.current.number]
            if about and len(old) == 1 and old[0]["sure"]:  # an old chat fits too, so ask
                if answer is None:
                    return Result(say=f"In this chat, or in {old[0]['title']}, {_day(old[0]['last_used'])}?",
                                  needs_answer=True)
                if _means_old_one(answer, old[0]):
                    return _open(old[0], about, tell)
            return Result()  # it was said just now, so the LLM can answer by itself
        here = chats.current.number
        if about and here and _mentions(about, [m["text"] for m in chats.messages_of(here)]):
            return Result(facts=f"From earlier in this chat:\n{chats.notes_about(here, about)}")
        when = ""
    if not about and not when and chats.current.messages:
        return _go_on_with_current()  # "what were we talking about": this chat, right now

    first_day = last_day = None
    if when:
        most, least = WHEN[when]
        first_day, last_day = datetime.now() - timedelta(days=most), datetime.now() - timedelta(days=least)
    found = chats.find(about, first_day, last_day)

    close = chats.closest(about) if about and not when and not found else []
    if not found and not close:
        off = "" if chats.is_on() else " Saving chats is switched off."
        what = f" about {about}" if about else ""
        return Result(say=f"I couldn't find a chat{what}{' from ' + when if when else ''}.{off}")

    if len(found) == 1 and found[0]["sure"]:
        return _open(found[0], about, tell)

    options = found[:3] or close
    if answer is not None:
        chosen = _which_one(answer, options)
        return _open(chosen, about, tell) if chosen else Result(say="Okay, never mind.")

    names = [f"{chat['title']}, {_day(chat['last_used'])}" for chat in options]
    if close:  # nothing really fits. Better to name the nearest ones than to give up
        return Result(say=f"I couldn't find one about {about}. The closest: {_listed(names)}. Is it one of those?",
                      needs_answer=True)
    if len(options) == 1:  # it might be this one, but we're not sure
        return Result(say=f"I'm not sure. Do you mean {names[0]}?",
                      needs_answer=True)
    more = f"I found {len(found)}. The latest are: " if len(found) > 3 else f"I found {len(found)}: "
    return Result(say=f"{more}{_listed(names)}. Which one?", needs_answer=True)


def _means_old_one(answer: str, chat: dict) -> bool:
    """The answer to "In this chat, or in Goa trip plan, yesterday?"."""
    words = set(re.findall(r"\w+", answer.lower()))
    if words & {"this", "here", "current", "no"}:
        return False
    name = set(re.findall(r"\w+", f"{chat['title']} {_day(chat['last_used'])}".lower()))
    return bool(words & (name | {"old", "older", "other", "earlier", "before", "second", "last"}))


def _mentions(about: str, texts: list[str]) -> bool:
    """Do these texts contain all the words?"""
    said = " ".join(texts).lower()
    return all(word in said for word in about.lower().split())


def _listed(names: list[str]) -> str:
    """ "A; B; and C" """
    return "; ".join(names[:-1]) + "; and " + names[-1] if len(names) > 1 else names[0]


def _open(chat: dict, about: str, tell: bool) -> Result:
    if not tell:
        chats.open_chat(chat["number"])
        return Result(say=f"Yes, I remember: {chat['title']}, {_day(chat['last_used'])}. Let's go on from there.")
    notes = (f"From an earlier chat between the user and you, {_day(chat['last_used'])}, "
             f"about: {chat['title']}\n{chats.notes_about(chat['number'], about)}")
    if chat["number"] != chats.current.number:
        chats.current.looked_up = notes  # for "and what was the budget?"
    return Result(facts=notes)


def _go_on_with_current() -> Result:
    said = "\n".join(f"{'User' if role == 'user' else 'Homeboy' if role == 'assistant' else 'Summary'}: {text}"
                     for role, text in chats.for_llm()[-8:])
    return Result(facts=f"What was said in this chat so far:\n{said}")


def _which_one(answer: str, options: list[dict]) -> dict | None:
    """Which chat did they mean? "Goa", "the one from yesterday", "the second one"."""
    words = re.findall(r"\w+", answer.lower())
    if not words or words[0] in ("no", "none", "neither"):
        return None
    if len(options) == 1:  # "Do you mean Goa trip plan?"
        return options[0] if is_yes(answer) else None

    # The option that shares the most words with the answer. This goes first:
    # in "the goa one", "one" isn't a number.
    def shared(chat: dict) -> int:
        name = re.findall(r"\w+", f"{chat['title']} {_day(chat['last_used'])}".lower())
        return len({w for w in words if len(w) > 2} & set(name) - {"the", "one", "chat", "about"})

    best = max(options, key=shared)
    if shared(best) > max(shared(chat) for chat in options if chat is not best):
        return best

    if "last" in words:  # the last one we said
        return options[-1]
    for word, place in WHICH.items():  # "one" comes late in WHICH, so in "the second one" the "second" counts
        if word in words:
            return options[place] if place < len(options) else None
    return None


def _day(moment: datetime) -> str:
    """ "today", "yesterday", "on Tuesday" or "on 3 December" """
    days = (datetime.now().date() - moment.date()).days
    if days < 2:
        return "yesterday" if days == 1 else "today"
    return f"on {moment:%A}" if days < 7 else f"on {moment.day} {moment:%B}"
