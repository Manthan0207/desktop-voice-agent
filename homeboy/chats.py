"""Your chats with Homeboy, saved so they survive a restart.

A chat is a "thread": questions and answers that belong together. You never have
to manage them. A new one starts after 30 quiet minutes, or when you say "new chat".

Two things are kept apart on purpose:
  - What YOU see: every message, exactly as it was said (the History page).
  - What the LLM gets: a summary of the older messages, plus the newest ones word
    for word. A long chat wouldn't fit in the LLM's memory otherwise.
Making a summary never changes or deletes the messages themselves.

Homeboy uses `current`, the chat you're in now. Old chats are found again with
find() (chat_search.py does the searching, tools/old_chats.py the voice commands).
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from homeboy import chat_search, config, storage
from homeboy.tools.base import looks_secret

HIDDEN = "(hidden: it looked like a password or PIN)"

# Answers from these tools are real conversation. The others ("volume up") are only
# commands: they're shown in the History, but they don't say what a chat is about.
TALK = ["", "search", "weather"]


@dataclass
class Chat:
    number: int | None = None  # its row in the database. None until something is saved
    summary: str = ""          # of the messages that are no longer in `messages`
    messages: list = field(default_factory=list)  # (role, text), oldest first
    last_used: datetime = field(default_factory=datetime.now)
    looked_up: str = ""        # from an old chat you asked about, for your next questions


current = Chat()


# ----- The database -----

def _rows(sql: str, values=()) -> list[dict]:
    with storage.database() as db:
        return db.execute(sql, values).fetchall()


def is_on() -> bool:
    """Saving chats can be switched off on the History page."""
    return storage.get_setting("history_on", True)


# ----- The chat you're in now -----

def for_llm() -> list[tuple[str, str]]:
    """What the LLM gets of this chat: notes about the older part (if there are any) with what
    was looked up in an old chat, and the newer messages. (llm.py leaves out what doesn't fit.)"""
    summary = "\n\n".join(text for text in (current.summary, current.looked_up) if text)
    return ([("summary", summary)] if summary else []) + current.messages


def save_turn(question: str, answer: str, tool: str = "") -> None:
    """Add a question and its answer to the current chat, and save them.

    tool: the tool that was used, or "" if the LLM just answered.
    """
    now = datetime.now().replace(microsecond=0)
    current.messages += [("user", question), ("assistant", answer)]
    current.last_used = now
    if not is_on():
        return
    with storage.database() as db:
        if current.number is None:
            current.number = db.execute("INSERT INTO chats (started, last_used) VALUES (%s, %s) RETURNING number",
                                        (now, now)).fetchone()["number"]
        else:
            db.execute("UPDATE chats SET last_used = %s WHERE number = %s", (now, current.number))
        for role, text in (("user", question), ("assistant", answer)):
            text = HIDDEN if looks_secret(text) else text
            db.execute("INSERT INTO messages (chat, role, text, tool, made) VALUES (%s, %s, %s, %s, %s)",
                       (current.number, role, text, tool, now))


def start_new() -> None:
    """The next question starts a new chat."""
    global current
    current = Chat()
    delete_old()


def check_current() -> None:
    """Call before each question: is this still the right chat?

    The voice assistant and the chat page in the browser are two programs that share
    the same chats. If you used one of them more recently, the other goes on there.
    """
    latest = _rows("SELECT number, last_used FROM chats ORDER BY last_used DESC LIMIT 1")
    if latest and latest[0]["last_used"] > current.last_used:
        open_chat(latest[0]["number"])
    elif current.number is not None and not _rows("SELECT 1 FROM chats WHERE number = %s", (current.number,)):
        start_new()  # deleted on the History page: forget it here too

    if datetime.now() - current.last_used > timedelta(minutes=config.NEW_CHAT_AFTER_MINUTES):
        start_new()


def continue_last() -> None:
    """After a restart: go on with the last chat, if it was only just used."""
    current.last_used = datetime.min
    check_current()


def open_chat(number: int) -> None:
    """Make an old chat the current one."""
    global current
    chat = _rows("SELECT * FROM chats WHERE number = %s", (number,))[0]
    newer = _rows("SELECT role, text FROM messages WHERE chat = %s AND number > %s ORDER BY number",
                  (number, chat["summarized_up_to"]))
    current = Chat(number, chat["summary"], [(m["role"], m["text"]) for m in newer],
                   chat["last_used"])


# ----- Looking back -----

def all_chats() -> list[dict]:
    """Every chat, the newest first, with a title even if none was made yet."""
    return [_with_title(chat) for chat in _rows("SELECT * FROM chats ORDER BY last_used DESC")]


def messages_of(number: int) -> list[dict]:
    """Every message of a chat, exactly as it was said."""
    return _rows("SELECT * FROM messages WHERE chat = %s ORDER BY number", (number,))


def find(about: str, first_day: datetime | None = None, last_day: datetime | None = None) -> list[dict]:
    """The chats that fit: one if it's clear, several if we can't tell, none if nothing fits.

    about: what it was about. "" means every chat that was a real conversation,
           not only commands, the newest first.
    first_day, last_day: only chats in which something was said between these days.
    Each chat also says if we're "sure" it's really about that.
    """
    talks = {row["chat"] for row in _rows("SELECT DISTINCT chat FROM messages WHERE tool = ANY(%s)", (TALK,))}
    chats = [chat for chat in all_chats() if chat["number"] in talks]
    if first_day and last_day:
        then = {row["chat"] for row in _rows("SELECT DISTINCT chat FROM messages WHERE made::date BETWEEN %s AND %s",
                                             (first_day.date(), last_day.date()))}
        chats = [chat for chat in chats if chat["number"] in then]
    if not about.strip():
        return [chat | {"sure": True} for chat in chats]
    by_number = {chat["number"]: chat for chat in chats}
    numbers, sure = chat_search.best(about, list(by_number))
    return [by_number[number] | {"sure": sure} for number in numbers]


def closest(about: str) -> list[dict]:
    """The three chats that come nearest, when find() found nothing that really fits."""
    by_number = {chat["number"]: chat for chat in find("")}
    return [by_number[number] for number in chat_search.closest(about, list(by_number))]


def notes_about(number: int, about: str = "") -> str:
    """What the LLM needs to know about an old chat: its summary, the parts that fit
    the question best, and how it ended."""
    messages = messages_of(number)
    matching = set(chat_search.best_messages(about, number)) if about else set()
    lines = _with_answers(messages, matching, also=range(len(messages) - 6, len(messages)))
    chat = _rows("SELECT * FROM chats WHERE number = %s", (number,))[0]
    if chat["summary"]:
        lines.insert(0, f"Notes about the first part: {chat['summary']}")
    return "\n".join(lines)


def earlier_in_this_chat(about: str) -> str:
    """What was said about this earlier in the chat you're in: the three questions that fit
    best, with their answers. Not the newest 10 messages: the LLM has those. "" if nothing fits."""
    if current.number is None or not about.strip():
        return ""
    messages = messages_of(current.number)[:-10]
    if not messages:
        return ""
    matching = set(chat_search.best_messages(about, current.number, before=messages[-1]["number"] + 1,
                                             least=chat_search.MAYBE))
    return "\n".join(_with_answers(messages, matching))


def _with_answers(messages: list[dict], matching: set[int], also=()) -> list[str]:
    """The matching messages as lines, each with the one before and after it (a question
    without its answer is no use), and the messages at the places in `also`."""
    wanted = set(also)
    for i, message in enumerate(messages):
        if message["number"] in matching:
            wanted |= {i - 1, i, i + 1}
    return [f"{'User' if m['role'] == 'user' else 'Homeboy'}: {m['text']}"
            for i, m in enumerate(messages) if i in wanted]


def _with_title(chat: dict) -> dict:
    if not chat["title"]:
        first = _rows("""SELECT text FROM messages WHERE chat = %s AND role = 'user'
                         ORDER BY tool <> ALL(%s), number LIMIT 1""", (chat["number"], TALK))
        chat["title"] = first[0]["text"][:60] if first else "Empty chat"
    return chat


# ----- Deleting and marking (the History page) -----

def delete(numbers: list[int]) -> None:
    """Delete chats for good, with every message."""
    with storage.database() as db:
        db.execute("DELETE FROM chats WHERE number = ANY(%s)", (numbers,))


def delete_old() -> None:
    """Delete the chats that weren't used for a long time (0 days = keep them forever)."""
    days = storage.get_setting("keep_chats_days", config.KEEP_CHATS_DAYS)
    if days:
        with storage.database() as db:
            db.execute("DELETE FROM chats WHERE last_used < %s", (datetime.now() - timedelta(days=days),))


def mark_misunderstood(message: int, yes: bool) -> None:
    """Remember that Homeboy got this one wrong, to turn it into a test case later."""
    with storage.database() as db:
        db.execute("UPDATE messages SET misunderstood = %s WHERE number = %s", (yes, message))


def misunderstood() -> set[int]:
    """The chats with something Homeboy got wrong."""
    return {row["chat"] for row in _rows("SELECT DISTINCT chat FROM messages WHERE misunderstood")}


# ----- Titles and summaries (made by tidy_chats.py) -----

def without_title() -> list[dict]:
    """Chats that were a real conversation but have no title yet, the newest first."""
    return _rows("""SELECT * FROM chats WHERE title = '' AND number IN
                    (SELECT chat FROM messages WHERE tool = ANY(%s)) ORDER BY last_used DESC""", (TALK,))


def set_title(number: int, title: str) -> None:
    with storage.database() as db:
        db.execute("UPDATE chats SET title = %s WHERE number = %s", (title, number))


def not_summarized(number: int) -> list[dict]:
    """The messages of a chat that aren't in its notes yet."""
    return _rows("""SELECT messages.* FROM messages JOIN chats ON chats.number = chat
                    WHERE chat = %s AND messages.number > summarized_up_to ORDER BY messages.number""", (number,))


def set_summary(number: int, summary: str, up_to: int, how_many: int) -> None:
    """Save the notes about the messages up to this one (how_many more than last time).
    If it's the current chat, use them right away."""
    with storage.database() as db:
        db.execute("UPDATE chats SET summary = %s, summarized_up_to = %s WHERE number = %s", (summary, up_to, number))
    if current.number == number:
        current.summary = summary
        del current.messages[:how_many]
