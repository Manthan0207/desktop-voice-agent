"""Housekeeping for chats, in the background: titles, notes about long chats, and learning
what new messages mean (for the search).

It uses the LLM, which can be slow on a small PC. So it's mostly done while Homeboy sleeps,
and it stops the moment you ask something (then it tries again next time).

Notes about a long chat work like this. When the chat gets too long for the LLM:
  1. The older half goes to the LLM, together with the notes so far.
  2. It writes the new notes as one short paragraph: what it's about, what was decided,
     what to keep in mind, what's still open. Within a size (llm.notes_words).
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
You get the notes so far and the next messages. Write the complete new notes as one short paragraph
of plain sentences: what the conversation is about, what the user decided, what to keep in mind
about the user and the people they mention (names, dates, numbers, needs, likes), and what is still open.
Rules:
- Keep what is still true from the notes so far. If something changed, write only how it is now.
- Leave out what is finished or no longer true, small talk, general advice, and anything that wasn't said.
- Say who each fact is about. Never write the same thing twice.
Use at most {words} words. Write notes, never copy the messages."""

# Added when the notes have grown too long. Your messages stay, so a detail that's left out can still be found.
TOO_LONG = """
The notes so far are longer than {words} words: make them shorter. Leave out what's finished or
no longer true, and join what belongs together."""

NOTES_TEXT = """Notes so far:
{notes}

Next messages:
{text}

Now write the complete new notes, only the lines."""

_busy = threading.Lock()  # only one at a time


def tidy_up(ask, room: int, words: int = 150) -> None:
    """Make the titles and notes that are still missing.

    ask:   a function that sends instructions and a text to the LLM and returns the
           answer, or None if it was stopped (see llm.ask_in_background).
    room:  how many tokens a chat may have (see llm.room_for_chat).
    words: how long the notes may be (see llm.notes_words).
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
            if not make_notes(chat, ask, room, words):
                return
    finally:
        _busy.release()


def tidy_current(ask, room: int, words: int = 150) -> None:
    """The chat got too long while you're still talking: make notes now, don't wait for sleep."""
    if not chats.is_on() or not _busy.acquire(blocking=False):
        return
    try:
        for chat in chats.all_chats():
            if chat["number"] == chats.current.number:
                make_notes(chat, ask, room, words)
    finally:
        _busy.release()


def make_notes(chat: dict, ask, room: int, words: int = 150) -> bool:
    """If a chat is too long, turn its older half into notes. The messages themselves stay.

    Normally that's one question to the LLM. A chat that's much too long (you switched to
    a smaller model) goes in parts, each saved right away, so nothing is cut off.
    Returns False if it was stopped.
    """
    notes, messages = chat["summary"], chats.not_summarized(chat["number"])
    if size(messages) + tokens(notes) <= room:
        return True  # it still fits

    while size(messages) > room // 2:
        older = oldest_part(messages, wanted=size(messages) - room // 2, most=room)
        if len(older) == len(messages):
            break  # always keep the last question word for word
        talk = [m for m in older if m["tool"] in chats.TALK + ["chat_find"]]  # not "volume up"
        if talk:
            text = as_text(talk)[:room * 4]  # (one endless message)
            too_long = len(notes.split()) > words
            instructions = NOTES_PROMPT.format(words=words) + (TOO_LONG.format(words=words) if too_long else "")
            answer = ask(instructions, NOTES_TEXT.format(notes=notes or "(none yet)", text=text))
            if answer is None:
                return False
            old_notes, notes = notes, clean_notes(answer, notes, text)
            # It dropped too much of the old notes (when shortening, a bit more may go).
            forgot = len(notes.split()) < min(len(old_notes.split()), words) * 0.6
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


left_out = []  # facts left out because of a number nobody said (evals/chat_notes.py shows them)


def clean_notes(answer: str, old_notes: str, text: str) -> str:
    """Keep only real notes: nothing twice, and no fact with a number nobody said.

    A line can hold several facts ("They take the train. Budget: 25,000."): only the
    one with the wrong number is left out. Returns "" if the LLM mostly copied the messages instead.
    """
    said = numbers(old_notes) | numbers(text)
    messages = text.splitlines()
    lines, copied = [], 0
    for line in answer.splitlines():
        line = line.strip().lstrip("-*• ").strip()
        if not line or line.endswith(":") or line in lines:
            continue
        if line.startswith("Assistant: ") or line in messages or f"User: {line}" in messages:
            copied += 1
            continue
        label, facts = re.match(r"((?:[A-Z][\w' ]{0,25}:)?)\s*(.*)", line).groups()  # "Decided:" "train; taxis."
        pieces = re.split(r"(?<=[.;])\s+", facts)
        kept = [piece for piece in pieces if not numbers(piece) - said]
        if len(kept) < len(pieces):
            log.info("left out a fact with a number that wasn't said")
            left_out.extend(piece for piece in pieces if piece not in kept)
        if kept:
            lines.append(f"{label} {' '.join(kept)}".strip())
    return "\n".join(lines) if copied < len(lines) else ""


# Times ("6:30", "6.30 pm") aren't checked: "half past six" may become "6:30".
TIME = re.compile(r"\b\d{1,2}:[0-5]\d\b|\b\d{1,2}\.[0-5]\d\s*[ap]\.?m\b", re.IGNORECASE)


def numbers(text: str) -> set[str]:
    """The numbers in a text, written the same way: "25,000", "25k" and "25000" are all "25".
    Not the small ones: "two" may become "2"."""
    found = re.findall(r"\d+", re.sub(r"(?<=\d)[.,](?=\d)", "", TIME.sub(" ", text)))
    return {number.rstrip("0") for number in found if int(number) > 12}


def as_text(messages: list[dict]) -> str:
    return "\n".join(f"{'User' if m['role'] == 'user' else 'Assistant'}: {m['text']}" for m in messages)


def clean_title(title: str) -> str:
    """ 'Title: "Planning a Goa Trip."' -> 'Planning a Goa Trip' """
    title = title.strip().splitlines()[0] if title.strip() else ""
    return title.removeprefix("Title:").strip(" \"'*.")[:60]
