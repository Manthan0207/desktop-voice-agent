"""Timers, alarms and reminders.

    "set a timer for 5 minutes"
    "remind me tomorrow at 9 am to pay the bill"
    "wake me up at 7"

They're saved in the database in your data folder (see storage.py), so they
survive when Homeboy is closed. Any that came due while it was closed are
announced as "missed" the next time it starts (load_saved).
One background thread checks the clock every second and calls on_due() for
each one that's due. Checking the real clock (instead of counting down) means
a reminder still goes off, a little late, if the laptop was asleep.
"""
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from homeboy import storage
from homeboy.tools.base import Result, log, private

LONGEST = timedelta(days=30)

# ----- Understanding durations: "5 minutes", "an hour and a half" -----

NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45,
    "forty-five": 45, "fifty": 50, "sixty": 60, "ninety": 90, "a couple of": 2,
}
UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}  # by the unit's first letter

NUMBER = r"\d+(?:\.\d+)?|" + "|".join(sorted(map(re.escape, NUMBER_WORDS), key=len, reverse=True))
UNIT = r"(?:seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?)"
# One piece of a duration: "5 minutes", "an hour", "an hour and a half".
PIECE = rf"(?:{NUMBER})\s*{UNIT}(?:\s+and\s+a\s+half)?"
# A whole duration: "half an hour", "1 hour 30 minutes", "1 hour and 30 minutes".
DURATION = rf"(?:half an hour|{PIECE}(?:\s+(?:and\s+)?{PIECE})*)"

# The ways a time can be said, in the order we trust them:
IN_DURATION = re.compile(rf"\b(?:in|after)\s+(?P<duration>{DURATION})\b")   # "in 10 minutes"
CLOCK = re.compile(                                                            # "at 5:30 pm", "for 7 am"
    r"\b(?P<word>at|for)\s+(?:(?P<noon>noon|midday|midnight)|"
    r"(?P<hour>\d{1,2})(?:[:.](?P<minute>\d{2}))?\s*(?P<half>am|pm|o'clock)?)\b"
)
TIMER_LENGTH = re.compile(rf"\b(?P<duration>{DURATION})\s+(?:timer|alarm)\b")  # "a 20 minute timer"
FOR_DURATION = re.compile(rf"\bfor\s+(?P<duration>{DURATION})\b")             # "timer for 5 minutes"
# "for" comes last on purpose: in "remind me at 5 pm to study for 2 hours",
# "for 2 hours" is part of the message, not the time.

# Words next to a clock time that say which day, or which half of the day:
# "TOMORROW at 9", "at 7 IN THE EVENING", "at 9 TONIGHT", "TOMORROW MORNING at 6".
# Only words right next to the time count, so "remind me at 5 pm to prepare
# for tomorrow's meeting" is still today, and the message keeps "tomorrow's".
DAY_WORDS = (
    r"day after tomorrow|tomorrow (?:morning|afternoon|evening|night)|tomorrow|tonight|"
    r"(?:in the|this) (?:morning|afternoon|evening|night)"
)
# One or two of them in a row: "tomorrow in the afternoon at 3".
WORDS_BEFORE = re.compile(rf"\b(?P<words>(?:{DAY_WORDS})(?:\s+(?:{DAY_WORDS}))?)\s+$")
WORDS_AFTER = re.compile(rf"^\s*(?P<words>(?:{DAY_WORDS})(?:\s+(?:{DAY_WORDS}))?)\b")
# ...or right after "remind me": "remind me tomorrow to call mom at 5 pm".
WORDS_AT_START = re.compile(
    rf"^(?:remind me|wake me(?: up)?|set (?:a|an) (?:reminder|alarm))\s+(?P<words>{DAY_WORDS})\b"
)


def _day_hints(words: list[str], wake_up: bool) -> tuple[int, str | None]:
    """From day words, work out (days ahead, "am"/"pm"/None)."""
    joined = " ".join(words)
    days_ahead = 2 if "day after tomorrow" in joined else 1 if "tomorrow" in joined else 0
    if re.search(r"morning", joined):
        half = "am"
    elif re.search(r"tonight|afternoon|evening|night", joined):
        half = "pm"
    else:
        half = "am" if wake_up else None  # alarms are usually for the morning
    return days_ahead, half


def _number(text: str) -> float:
    return float(text) if text[0].isdigit() else NUMBER_WORDS[text]


def duration_seconds(duration: str) -> float:
    """Turn "1 hour and 30 minutes" (or "half an hour") into seconds."""
    if duration == "half an hour":
        return 1800
    total = 0.0
    for piece in re.finditer(rf"(?P<number>{NUMBER})\s*(?P<unit>{UNIT})(?P<half>\s+and\s+a\s+half)?", duration):
        amount = _number(piece["number"]) + (0.5 if piece["half"] else 0)
        total += amount * UNIT_SECONDS[piece["unit"][0]]
    return total


def find_time(text: str, now: datetime) -> tuple[datetime, str, str] | None:
    """Find when the user means in what they said.

    Returns (when, the text with the time words removed, how it was said), or
    None if there's no time. "how it was said" is "duration" ("in 10 minutes")
    or "clock" ("at 5 pm"), so the answer can be said back the same way.
    """
    for found in IN_DURATION.finditer(text):
        seconds = duration_seconds(found["duration"])
        if seconds > 0:
            return now + timedelta(seconds=seconds), _without(text, found.start(), found.end()), "duration"

    for found in CLOCK.finditer(text):
        before = WORDS_BEFORE.search(text[:found.start()])
        after = WORDS_AFTER.search(text[found.end():])
        words = [match["words"] for match in (before, after) if match]
        at_start = None if words else WORDS_AT_START.search(text[:found.start()])
        if at_start:
            words = [at_start["words"]]
        days_ahead, half_hint = _day_hints(words, wake_up=text.startswith("wake me"))
        when = _clock_to_datetime(found, now, days_ahead, half_hint)
        if when is not None:
            # Remove the time together with its day words.
            start = before.start() if before else found.start()
            end = found.end() + (after.end() if after else 0)
            rest = _without(text, start, end)
            if at_start:
                rest = _without(rest, at_start.start("words"), at_start.end("words"))
            return when, rest, "clock"

    for pattern in (TIMER_LENGTH, FOR_DURATION):
        found = pattern.search(text)
        if found and duration_seconds(found["duration"]) > 0:
            when = now + timedelta(seconds=duration_seconds(found["duration"]))
            return when, _without(text, found.start(), found.end()), "duration"
    return None


def _without(text: str, start: int, end: int) -> str:
    """The text with the part from start to end cut out."""
    return re.sub(r"\s+", " ", text[:start] + " " + text[end:]).strip()


def _clock_to_datetime(clock: re.Match, now: datetime, days_ahead: int,
                       half_hint: str | None) -> datetime | None:
    """Turn "at 5:30 pm" into a date and time.

    days_ahead: 1 if they said "tomorrow", 2 for "day after tomorrow", else 0.
    half_hint:  "am" or "pm" if they said "in the morning", "tonight" and so on.
    """
    if clock["noon"]:
        hour, minute, half = (0 if clock["noon"] == "midnight" else 12), 0, "set"
    else:
        # "for 7" alone is too unclear ("for 7 minutes" is a duration, handled elsewhere).
        if clock["word"] == "for" and not clock["half"] and not clock["minute"]:
            return None
        hour, minute = int(clock["hour"]), int(clock["minute"] or 0)
        half = clock["half"] if clock["half"] in ("am", "pm") else None
        if hour > 23 or minute > 59 or (half and not 1 <= hour <= 12):
            return None
        if half is None and 1 <= hour <= 12:
            half = half_hint
        if half == "pm" and hour == 12 and half_hint == "pm" and clock["half"] is None:
            hour, half = 0, "set"  # "12 tonight" means midnight
        if half == "pm" and hour != 12:
            hour += 12
        elif half == "am" and hour == 12:
            hour = 0

    # Without am/pm, "at 7" could be 7 AM or 7 PM: try both.
    if half or hour > 12 or hour == 0:
        hours = [hour]
    elif hour == 12:
        # "at 12": noon or midnight. "tomorrow at 12" means noon.
        hours = [12] if days_ahead else [12, 0]
    else:
        hours = [hour, hour + 12]

    if days_ahead:
        # "tomorrow at 9": that day, the earliest of the options (9 AM, not 9 PM).
        day = now + timedelta(days=days_ahead)
        return min(day.replace(hour=h, minute=minute, second=0, microsecond=0) for h in hours)

    # Otherwise: whichever option comes next. If it's already passed today, it means tomorrow.
    options = []
    for h in hours:
        when = now.replace(hour=h, minute=minute, second=0, microsecond=0)
        if when <= now:
            when += timedelta(days=1)
        options.append(when)
    return min(options)


def find_message(text: str) -> tuple[str, str]:
    """Find what to remind about.

    "remind me to call my mom" -> ("to", "call your mom")
    Returns ("", "") if there's nothing to remind about (a plain timer).
    """
    found = re.search(r"\b(?P<joiner>to|that|about)\s+(?P<message>.+)$", text)
    if not found:
        return "", ""
    # Say it back from Homeboy's side: "my mom" -> "your mom".
    swaps = {"my": "your", "me": "you", "i": "you", "i'm": "you're", "myself": "yourself"}
    message = " ".join(swaps.get(word, word) for word in found["message"].split())
    return found["joiner"], message


# ----- Keeping track of reminders -----

@dataclass(eq=False)  # eq=False: two reminders are only "the same" if they're the same object
class Reminder:
    when: datetime
    kind: str        # "timer", "alarm" or "reminder"
    message: str     # what to remind about ("" for timers and alarms)
    joiner: str      # the word before the message: "to", "that" or "about"
    length: str      # for timers: how long, like "5 minutes"
    made: datetime = field(default_factory=datetime.now)
    number: int = 0  # its row number in the database


# The reminders waiting to go off. The database has the same ones, so they
# survive a restart: we add and remove in both places, holding _lock.
_reminders: list[Reminder] = []
_lock = threading.Lock()
_watcher_started = False


def _print_it(text: str) -> None:
    print(f"[reminder] {text}")


# Called with the text to say when a reminder is due. assistant.py replaces this
# with a function that beeps and speaks.
on_due = _print_it


# ----- Saving reminders in the database -----

def _open_table(db) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS reminders (
        number INTEGER PRIMARY KEY, due TEXT, kind TEXT, message TEXT,
        joiner TEXT, length TEXT, made TEXT)""")


def _save(reminder: Reminder) -> None:
    """Add a reminder to the database, and note its row number."""
    with storage.database() as db:
        _open_table(db)
        row = db.execute(
            "INSERT INTO reminders (due, kind, message, joiner, length, made) VALUES (?, ?, ?, ?, ?, ?)",
            (reminder.when.isoformat(), reminder.kind, reminder.message, reminder.joiner,
             reminder.length, reminder.made.isoformat()),
        )
    reminder.number = row.lastrowid


def _delete(gone: list[Reminder]) -> None:
    """Remove reminders from the database (they went off, or were cancelled)."""
    with storage.database() as db:
        _open_table(db)
        db.executemany("DELETE FROM reminders WHERE number = ?", [(r.number,) for r in gone])


def load_saved(now: datetime | None = None) -> None:
    """Bring back the reminders saved before Homeboy was closed. Call once at start.

    Ones still to come wait as usual. Ones that came due while Homeboy was closed
    are announced together (through on_due), then forgotten.
    """
    now = now or datetime.now()
    with storage.database() as db:
        _open_table(db)
        rows = db.execute("SELECT due, kind, message, joiner, length, made, number FROM reminders").fetchall()
    saved = [Reminder(datetime.fromisoformat(due), kind, message, joiner, length,
                      datetime.fromisoformat(made), number)
             for due, kind, message, joiner, length, made, number in rows]

    missed = sorted((r for r in saved if r.when <= now), key=lambda r: r.when)
    with _lock:
        _reminders.extend(r for r in saved if r.when > now)
        _delete(missed)
        still_waiting = bool(_reminders)
    if still_waiting:
        _start_watcher()
    log.info("loaded %d saved reminders, %d missed", len(saved) - len(missed), len(missed))

    if missed:
        said = [f"{_what_it_was(r)} {_clock_words(r.when, now)}" for r in missed]
        on_due("While I was off, you missed " + "; and ".join(said) + ".")


def _what_it_was(reminder: Reminder) -> str:
    """Like "your timer for 5 minutes", "your alarm" or "your reminder to call mom"."""
    if reminder.kind == "timer":
        return f"your timer for {reminder.length}"
    if reminder.kind == "alarm":
        return "your alarm"
    return f"your reminder {reminder.joiner} {reminder.message}"


# ----- Saying times -----

def _describe_duration(seconds: float) -> str:
    """Turn 5400 seconds into "1 hour and 30 minutes", and 1209600 into "14 days"."""
    seconds = round(seconds)
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    parts = [f"{amount} {unit}" + ("s" if amount != 1 else "")
             for amount, unit in ((days, "day"), (hours, "hour"), (minutes, "minute"), (secs, "second"))
             if amount]
    return " and ".join(parts) if parts else "0 seconds"


def _roughly(seconds: float) -> str:
    """How long is left, the way people say it: "2 hours", not "1 hour and 59 minutes and 52 seconds"."""
    if seconds >= 86400:
        nearest = 3600  # a day or more: to the hour
    elif seconds >= 120:
        nearest = 60    # to the minute
    else:
        nearest = 1     # almost there: the seconds matter
    return _describe_duration(round(seconds / nearest) * nearest)


def _clock_words(moment: datetime, now: datetime) -> str:
    """Like "at 5:30 PM", "tomorrow at 7:00 AM", "yesterday at 9:00 AM" or "on Friday at 9:00 AM"."""
    clock = moment.strftime("%I:%M %p").lstrip("0")
    days = (moment.date() - now.date()).days
    if days == 0:
        return f"at {clock}"
    if days == 1:
        return f"tomorrow at {clock}"
    if days == -1:
        return f"yesterday at {clock}"
    if 1 < days < 7:
        return f"on {moment.strftime('%A')} at {clock}"
    return f"on {moment.strftime('%A %d %B')} at {clock}"  # further away: say the date too


def check_due(now: datetime) -> None:
    """Say every reminder whose time has come. The watcher thread calls this every second."""
    with _lock:
        due = [reminder for reminder in _reminders if reminder.when <= now]
        for reminder in due:
            _reminders.remove(reminder)
        if due:
            _delete(due)

    for reminder in due:
        if reminder.kind == "timer":
            text = f"Hey, time's up! Your timer for {reminder.length} is done."
        elif reminder.kind == "alarm":
            text = f"Hey, it's {reminder.when.strftime('%I:%M %p').lstrip('0')}. Your alarm is going off."
        else:
            text = f"Hey, reminder: {reminder.message}."
        log.info("%s due: %s", reminder.kind, private(text))
        on_due(text)


def _watch() -> None:
    while True:
        time.sleep(1)
        try:
            check_due(datetime.now())
        except Exception:
            log.exception("reminder check failed")


def _start_watcher() -> None:
    global _watcher_started
    with _lock:
        if _watcher_started:
            return
        _watcher_started = True
    threading.Thread(target=_watch, daemon=True).start()


def set_reminder(text: str, now: datetime | None = None) -> Result:
    """Set a timer, alarm or reminder from what the user said."""
    now = now or datetime.now()
    found = find_time(text, now)
    if found is None:
        # needs_answer: Homeboy listens for the answer ("in 10 minutes") and
        # calls this again with it added to the text.
        return Result(say="When should I remind you?", needs_answer=True)

    when, rest, how = found
    if when - now > LONGEST:
        return Result(say="I can only set reminders up to 30 days ahead.")

    # Something to remind about: a reminder. Nothing, at a clock time ("at 5 pm",
    # "wake me up at 7"): an alarm. Nothing, after a while ("for 5 minutes"): a timer.
    joiner, message = find_message(rest)
    if message:
        kind = "reminder"
    elif how == "clock" or "alarm" in text or text.startswith("wake me"):
        kind = "alarm"
    else:
        kind = "timer"
    seconds = (when - now).total_seconds()
    reminder = Reminder(when, kind, message, joiner, length=_describe_duration(seconds), made=now)
    with _lock:
        _save(reminder)
        _reminders.append(reminder)
    _start_watcher()
    log.info("%s set for %s: %s", kind, when.isoformat(timespec="seconds"), private(message))

    # Answer the way it was asked: "in 10 minutes" or "at 5:30 PM".
    if how == "duration":
        when_words = f"in {_describe_duration(seconds)}"
    else:
        when_words = _clock_words(when, now)

    if kind == "reminder":
        return Result(say=f"Okay, I'll remind you {when_words} {joiner} {message}.")
    if kind == "alarm":
        return Result(say=f"Alarm set {when_words}.")
    return Result(say=f"Timer set, done {when_words}.")


def list_reminders(now: datetime | None = None) -> Result:
    now = now or datetime.now()
    with _lock:
        waiting = sorted(_reminders, key=lambda reminder: reminder.when)
    if not waiting:
        return Result(say="You don't have any timers or reminders.")

    lines = []
    for reminder in waiting:
        left = _roughly((reminder.when - now).total_seconds())
        what = reminder.message or ("an alarm" if reminder.kind == "alarm" else "a timer")
        lines.append(f"{what}, in {left}")
    count = len(waiting)
    return Result(say=f"You have {count} {'reminder' if count == 1 else 'reminders'}: " + "; ".join(lines) + ".")


def cancel_reminders(kind: str = "reminder", every: bool = True) -> Result:
    """Cancel timers, alarms or reminders.

    kind:  "timer" or "alarm" cancels only those. "reminder" means any kind.
    every: True cancels all of them ("cancel my timers"); False only the one
           set most recently ("cancel my timer").
    """
    with _lock:
        matching = [r for r in _reminders if kind == "reminder" or r.kind == kind]
        if not every:
            matching = sorted(matching, key=lambda reminder: reminder.made)[-1:]
        for reminder in matching:
            _reminders.remove(reminder)
        _delete(matching)
        left = len(_reminders)
    log.info("cancelled %d (%s)", len(matching), kind)

    if not matching:
        return Result(say=f"You don't have any {kind}s to cancel.")
    if len(matching) == 1:
        one = matching[0]
        what = f"your {one.kind}" + (f" {one.joiner} {one.message}" if one.message else "")
        reply = f"Cancelled {what}."
    else:
        reply = f"Cancelled {len(matching)} {kind}s."
    if left:
        reply += f" You still have {left} more."
    return Result(say=reply)
