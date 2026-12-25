"""Your chats with Homeboy, saved so they survive a restart.

A chat is a "thread": questions and answers that belong together. You never have
to manage them. A new one starts after 30 quiet minutes, or when you say "new chat".

Two things are kept apart on purpose:
  - What YOU see: every message, exactly as it was said (the History page).
  - What the LLM gets: a summary of the older messages, plus the newest ones word
    for word. A long chat wouldn't fit in the LLM's memory otherwise.
Making a summary never changes or deletes the messages themselves.

Homeboy uses `current`, the chat you're in now. Old chats are found again with
find() (see tools/old_chats.py for the voice commands).
"""
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from homeboy import config, storage
from homeboy.tools.base import looks_secret

HIDDEN = "(hidden: it looked like a password or PIN)"

# Answers from these tools are real conversation. The others ("volume up") are only
# commands: they're shown in the History, but they don't say what a chat is about.
TALK = ("", "search", "weather")


@dataclass
class Chat:
    number: int | None = None  # its row in the database. None until something is saved
    summary: str = ""          # of the messages that are no longer in `messages`
    messages: list = field(default_factory=list)  # (role, text), oldest first
    last_used: datetime = field(default_factory=datetime.now)


current = Chat()


# ----- The database -----

def _open_tables(db) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS chats (
        number INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT DEFAULT '', summary TEXT DEFAULT '',
        summarized_up_to INTEGER DEFAULT 0, started TEXT, last_used TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS messages (
        number INTEGER PRIMARY KEY AUTOINCREMENT, chat INTEGER, role TEXT, text TEXT,
        tool TEXT, made TEXT, misunderstood INTEGER DEFAULT 0)""")
    # A word index, so searching is quick. "porter": "fixing" also finds "fixed".
    db.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS message_words
                  USING fts5(text, tokenize='porter unicode61')""")


def _rows(sql: str, values=()) -> list[dict]:
    with storage.database() as db:
        _open_tables(db)
        found = db.execute(sql, values)
        names = [column[0] for column in found.description]
        return [dict(zip(names, row)) for row in found.fetchall()]


def is_on() -> bool:
    """Saving chats can be switched off on the History page."""
    return storage.get_setting("history_on", True)


# ----- The chat you're in now -----

def for_llm() -> list[tuple[str, str]]:
    """What the LLM gets of this chat: a summary (if there is one) and the newest messages."""
    summary = [("summary", current.summary)] if current.summary else []
    return summary + current.messages[-config.MAX_HISTORY:]


def save_turn(question: str, answer: str, tool: str = "") -> None:
    """Add a question and its answer to the current chat, and save them.

    tool: the tool that was used, or "" if the LLM just answered.
    """
    now = datetime.now().replace(microsecond=0)
    current.messages += [("user", question), ("assistant", answer)]
    current.last_used = now
    if not is_on():
        return
    now = now.isoformat(timespec="seconds")
    with storage.database() as db:
        _open_tables(db)
        if current.number is None:
            current.number = db.execute("INSERT INTO chats (started, last_used) VALUES (?, ?)",
                                        (now, now)).lastrowid
        else:
            db.execute("UPDATE chats SET last_used = ? WHERE number = ?", (now, current.number))
        for role, text in (("user", question), ("assistant", answer)):
            text = HIDDEN if looks_secret(text) else text
            number = db.execute("INSERT INTO messages (chat, role, text, tool, made) VALUES (?, ?, ?, ?, ?)",
                                (current.number, role, text, tool, now)).lastrowid
            if tool != "chat_find":  # "find our Goa chat" shouldn't be a result itself
                db.execute("INSERT INTO message_words (rowid, text) VALUES (?, ?)", (number, text))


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
    if latest and datetime.fromisoformat(latest[0]["last_used"]) > current.last_used:
        open_chat(latest[0]["number"])
    elif current.number is not None and not _rows("SELECT 1 FROM chats WHERE number = ?", (current.number,)):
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
    chat = _rows("SELECT * FROM chats WHERE number = ?", (number,))[0]
    newer = _rows("SELECT role, text FROM messages WHERE chat = ? AND number > ? ORDER BY number",
                  (number, chat["summarized_up_to"]))
    current = Chat(number, chat["summary"], [(m["role"], m["text"]) for m in newer],
                   datetime.fromisoformat(chat["last_used"]))


# ----- Looking back -----

def all_chats() -> list[dict]:
    """Every chat, the newest first, with a title even if none was made yet."""
    return [_with_title(chat) for chat in _rows("SELECT * FROM chats ORDER BY last_used DESC")]


def messages_of(number: int) -> list[dict]:
    """Every message of a chat, exactly as it was said."""
    return _rows("SELECT * FROM messages WHERE chat = ? ORDER BY number", (number,))


def find(words: str, first_day: datetime | None = None, last_day: datetime | None = None) -> list[dict]:
    """The chats that fit best, the newest first.

    words: what it was about. Chats that contain the most of these words win.
           "" means any chat that was a real conversation, not only commands.
    first_day, last_day: only chats used between these days.
    """
    talks = {row["chat"] for row in _rows(
        f"SELECT DISTINCT chat FROM messages WHERE tool IN ({','.join('?' * len(TALK))})", TALK)}
    chats = [chat for chat in all_chats() if chat["number"] in talks]
    if first_day and last_day:
        chats = [chat for chat in chats if
                 first_day.date() <= datetime.fromisoformat(chat["last_used"]).date() <= last_day.date()]
    words = re.findall(r"\w+", words.lower())
    if not words:
        return chats

    # How many of the words does each chat have, in its messages or its title?
    score = dict.fromkeys((chat["number"] for chat in chats), 0)
    for word in words:
        in_title = {chat["number"] for chat in chats if word in chat["title"].lower()}
        in_messages = {row["chat"] for row in _rows("""SELECT DISTINCT messages.chat FROM message_words
                            JOIN messages ON messages.number = message_words.rowid
                            WHERE message_words MATCH ?""", (f'"{word}"',))}
        for number in (in_title | in_messages) & score.keys():
            score[number] += 1
    best = max(score.values(), default=0)
    return [chat for chat in chats if best and score[chat["number"]] == best]


def notes_about(number: int, words: str = "") -> str:
    """What the LLM needs to know about an old chat: its summary, the messages with
    the words that were asked about, and how it ended."""
    messages = messages_of(number)
    about = set()
    for word in re.findall(r"\w+", words.lower()):
        about |= {row["rowid"] for row in _rows(
            "SELECT rowid FROM message_words WHERE message_words MATCH ?", (f'"{word}"',))}
    matching = [i for i, message in enumerate(messages) if message["number"] in about][-6:]
    # A question without its answer (or the other way round) is no use: take the neighbours too.
    wanted = {j for i in matching for j in (i - 1, i, i + 1)} | set(range(len(messages) - 6, len(messages)))
    lines = [f"{'User' if m['role'] == 'user' else 'Homeboy'}: {m['text']}"
             for i, m in enumerate(messages) if i in wanted]
    chat = _rows("SELECT * FROM chats WHERE number = ?", (number,))[0]
    if chat["summary"]:
        lines.insert(0, f"Summary of the first part: {chat['summary']}")
    return "\n".join(lines)


def _with_title(chat: dict) -> dict:
    if not chat["title"]:
        marks = ",".join("?" * len(TALK))
        first = _rows(f"""SELECT text FROM messages WHERE chat = ? AND role = 'user'
                          ORDER BY tool NOT IN ({marks}), number LIMIT 1""", (chat["number"], *TALK))
        chat["title"] = first[0]["text"][:60] if first else "Empty chat"
    return chat


# ----- Deleting and marking (the History page) -----

def delete(numbers: list[int]) -> None:
    """Delete chats for good, with every message."""
    with storage.database() as db:
        _open_tables(db)
        for number in numbers:
            db.execute("DELETE FROM message_words WHERE rowid IN (SELECT number FROM messages WHERE chat = ?)",
                       (number,))
            db.execute("DELETE FROM messages WHERE chat = ?", (number,))
            db.execute("DELETE FROM chats WHERE number = ?", (number,))


def delete_old() -> None:
    """Delete the chats that weren't used for a long time (0 days = keep them forever)."""
    days = storage.get_setting("keep_chats_days", config.KEEP_CHATS_DAYS)
    if days:
        limit = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
        delete([chat["number"] for chat in _rows("SELECT number FROM chats WHERE last_used < ?", (limit,))])


def mark_misunderstood(message: int, yes: bool) -> None:
    """Remember that Homeboy got this one wrong, to turn it into a test case later."""
    with storage.database() as db:
        _open_tables(db)
        db.execute("UPDATE messages SET misunderstood = ? WHERE number = ?", (int(yes), message))


def misunderstood() -> set[int]:
    """The chats with something Homeboy got wrong."""
    return {row["chat"] for row in _rows("SELECT DISTINCT chat FROM messages WHERE misunderstood = 1")}


# ----- Titles and summaries (made by tidy_chats.py) -----

def without_title() -> list[dict]:
    """Chats that were a real conversation but have no title yet, the newest first."""
    marks = ",".join("?" * len(TALK))
    return _rows(f"""SELECT * FROM chats WHERE title = '' AND number IN
                     (SELECT chat FROM messages WHERE tool IN ({marks})) ORDER BY last_used DESC""", TALK)


def set_title(number: int, title: str) -> None:
    with storage.database() as db:
        db.execute("UPDATE chats SET title = ? WHERE number = ?", (title, number))


def set_summary(number: int, summary: str, up_to: int) -> None:
    """Save a summary of the messages up to this one. If it's the current chat, use it right away."""
    with storage.database() as db:
        db.execute("UPDATE chats SET summary = ?, summarized_up_to = ? WHERE number = ?", (summary, up_to, number))
    if current.number == number:
        open_chat(number)
