"""Housekeeping for chats, in the background: titles, notes about long chats, and learning
what new messages mean (for the search).

It uses the LLM, which can be slow on a small PC. So it's mostly done while Homeboy sleeps,
and it stops the moment you ask something (then it tries again next time).

Notes about a long chat work like this. When the chat gets too long for the LLM:
  1. The older half goes to the LLM, together with the notes so far.
  2. It writes the new notes: one short fact per line.
  3. The newer half stays word for word.
Only what the LLM gets is made shorter. You still see every message on the History page.
"""
import logging
import re
import threading

from homeboy import chat_search, chats
from homeboy.llm import tokens

log = logging.getLogger("homeboy")

TITLE_PROMPT = """Give this conversation a title of two to five words. Name the thing the user
is working on or asking about, so they recognize it later. Like: Goa trip plan, Python homework help.
Answer with only the title."""

NOTES_PROMPT = """You keep notes about a conversation between a user and an assistant, to remember it later.
You get the notes so far and the next messages. Write the complete new notes:
- One short fact per line, starting with "- ".
- Keep every old note that is still true. If something changed, write only how it is now.
- Add what's new: what the user plans, decides, likes or needs, names, dates, numbers, open questions.
- Say who each fact is about. Never write the same fact twice.
- Leave out small talk, general advice, and anything that wasn't said.
Use at most {words} words. Write notes, never copy the messages."""

NOTES_TEXT = """Notes so far:
{notes}

Next messages:
{text}

Now write the complete new notes, only the lines."""

_busy = threading.Lock()  # only one at a time


def tidy_up(ask, room: int) -> None:
    """Make the titles and notes that are still missing.

    ask:  a function that sends instructions and a text to the LLM and returns the
          answer, or None if it was stopped (see llm.ask_in_background).
    room: how many tokens a chat may have (see llm.room_for_chat).
    """
    if not chats.is_on() or not _busy.acquire(blocking=False):
        return
    try:
        for chat in chats.without_title()[:3]:
            text = as_text(chats.messages_of(chat["number"])[:8])
            title = ask(TITLE_PROMPT, text)
            if title is None:
                return
            chats.set_title(chat["number"], clean_title(title) or "Chat")
        chat_search.learn_new_messages()  # so they can be found by meaning
        for chat in chats.all_chats()[:3]:
            if not make_notes(chat, ask, room):
                return
    finally:
        _busy.release()


def tidy_current(ask, room: int) -> None:
    """The chat got too long while you're still talking: make notes now, don't wait for sleep."""
    if not chats.is_on() or not _busy.acquire(blocking=False):
        return
    try:
        for chat in chats.all_chats():
            if chat["number"] == chats.current.number:
                make_notes(chat, ask, room)
    finally:
        _busy.release()


def make_notes(chat: dict, ask, room: int) -> bool:
    """If a chat is too long, turn its older half into notes. The messages themselves stay.

    Normally that's one question to the LLM. A chat that's much too long (you switched to
    a smaller model) goes in parts, each saved right away, so nothing is cut off.
    Returns False if it was stopped.
    """
    notes, messages = chat["summary"], chats.not_summarized(chat["number"])
    if size(messages) + tokens(notes) <= room:
        return True  # it still fits
    words = max(100, min(400, room // 8))  # a model that can read more gets longer notes

    while size(messages) > room // 2:
        older = oldest_part(messages, wanted=size(messages) - room // 2, most=room)
        if len(older) == len(messages):
            break  # always keep the last question word for word
        talk = [m for m in older if m["tool"] in chats.TALK + ["chat_find"]]  # not "volume up"
        if talk:
            text = as_text(talk)[:room * 4]  # (one endless message)
            answer = ask(NOTES_PROMPT.format(words=words),
                         NOTES_TEXT.format(notes=notes or "(none yet)", text=text))
            if answer is None:
                return False
            old_notes, notes = notes, clean_notes(answer, notes, text)
            forgot = len(notes.split()) < len(old_notes.split()) * 0.6  # it dropped too much of the old notes
            if not notes or forgot:
                log.info("the LLM's notes about a chat weren't usable")
                return True  # the messages stay, and we try again next time
        chats.set_summary(chat["number"], notes, up_to=older[-1]["number"], how_many=len(older))
        messages = messages[len(older):]
    return True


def size(messages: list[dict]) -> int:
    return sum(tokens(m["text"]) for m in messages)


def oldest_part(messages: list[dict], wanted: int, most: int) -> list[dict]:
    """The oldest questions with their answers: about `wanted` tokens, and no more than `most`."""
    end = 0
    for i in range(1, len(messages) + 1):
        if i == len(messages) or messages[i]["role"] == "user":  # a question ends its part before the next one
            if end and size(messages[:i]) > most:
                break
            end = i
            if size(messages[:end]) >= wanted:
                break
    return messages[:end]


def clean_notes(answer: str, old_notes: str, text: str) -> str:
    """Keep only real notes: no line twice, and no number nobody said.

    Returns "" if the LLM mostly copied the messages instead: those aren't notes.
    """
    said = numbers(old_notes) | numbers(text)
    messages = text.splitlines()
    lines, copied = [], 0
    for line in answer.splitlines():
        line = line.strip().lstrip("-*• ").strip()
        if not line or line.endswith(":") or f"- {line}" in lines:
            continue
        if line.startswith("Assistant: ") or line in messages or f"User: {line}" in messages:
            copied += 1
            continue
        if numbers(line) - said:
            log.info("left out a note with a number that wasn't said")
            continue
        lines.append(f"- {line}")
    return "\n".join(lines) if copied < len(lines) else ""


def numbers(text: str) -> set[str]:
    """The numbers in a text, written the same way: "25,000", "25k" and "25000" are all "25".
    Not the small ones: "two" may become "2"."""
    found = re.findall(r"\d+", re.sub(r"(?<=\d)[.,](?=\d)", "", text))
    return {number.rstrip("0") for number in found if int(number) > 12}


def as_text(messages: list[dict]) -> str:
    return "\n".join(f"{'User' if m['role'] == 'user' else 'Assistant'}: {m['text']}" for m in messages)


def clean_title(title: str) -> str:
    """ 'Title: "Planning a Goa Trip."' -> 'Planning a Goa Trip' """
    title = title.strip().splitlines()[0] if title.strip() else ""
    return title.removeprefix("Title:").strip(" \"'*.")[:60]
