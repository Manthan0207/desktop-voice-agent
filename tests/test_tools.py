"""Tests for the tools. Run with:  uv run pytest

Nothing really happens on the PC: tools run in pretend mode, so apps aren't
opened and the volume isn't changed. We only check what WOULD have been done.
"""
from datetime import datetime, timedelta

import psycopg
import pytest

from homeboy import router, storage
from homeboy.tools import apps, base, pc, reminders

# A fixed "now", so the time tests give the same answer every day: Wed 16 Dec 2026, 10:50 PM.
NOW = datetime(2026, 12, 16, 22, 50)


@pytest.fixture(autouse=True)
def pretend(monkeypatch):
    """Every test runs in pretend mode, and starts with an empty list of actions.

    The background clock-checker is turned off: tests use a fixed date in the past,
    so the real clock would set off their reminders. Tests call check_due() themselves.
    """
    base.PRETEND = True
    base.done.clear()
    monkeypatch.setattr(reminders, "_start_watcher", lambda: None)
    yield
    reminders.cancel_reminders("reminder", every=True)


@pytest.fixture(scope="session", autouse=True)
def app_list():
    apps.load_app_list()


# ----- Understanding times -----

@pytest.mark.parametrize("said, minutes", [
    ("remind me in 20 minutes to drink water", 20),
    ("set a timer for 5 minutes", 5),
    ("timer for 30 seconds", 0.5),
    ("remind me in an hour", 60),
    ("remind me in half an hour", 30),
    ("remind me in an hour and a half", 90),
    ("remind me in 1 hour 30 minutes", 90),
    ("remind me in 1 hour and 15 minutes", 75),
    ("remind me in 2 hrs", 120),
    ("set a timer for ten minutes", 10),
    ("remind me after 45 mins to stretch", 45),
    ("set a 20 minute timer", 20),
    ("remind me in 1.5 hours", 90),
])
def test_durations(said, minutes):
    when, _, _ = reminders.find_time(said, NOW)
    assert (when - NOW).total_seconds() == minutes * 60


@pytest.mark.parametrize("said, expected", [
    ("remind me at 11 pm to sleep", datetime(2026, 12, 16, 23, 0)),          # later today
    ("remind me at 5:30 pm to call mom", datetime(2026, 12, 17, 17, 30)),   # passed: tomorrow
    ("set an alarm for 6 am", datetime(2026, 12, 17, 6, 0)),
    ("remind me at 7 to eat", datetime(2026, 12, 17, 7, 0)),                # 7 AM comes before 7 PM
    ("remind me at 11 to stretch", datetime(2026, 12, 16, 23, 0)),          # 11 PM is sooner than 11 AM
    ("remind me at 23:15 to lock the door", datetime(2026, 12, 16, 23, 15)),
    ("remind me at noon to eat", datetime(2026, 12, 17, 12, 0)),
    ("remind me at midnight to sleep", datetime(2026, 12, 17, 0, 0)),
    ("remind me at 12 am", datetime(2026, 12, 17, 0, 0)),
    ("remind me at 12 pm", datetime(2026, 12, 17, 12, 0)),
    ("remind me at 5.30 pm to call", datetime(2026, 12, 17, 17, 30)),       # "5.30" like "5:30"
])
def test_clock_times(said, expected):
    when, _, _ = reminders.find_time(said, NOW)
    assert when == expected


MORNING = datetime(2026, 12, 16, 8, 0)  # Wed 16 Dec, 8:00 AM


@pytest.mark.parametrize("said, expected", [
    # "tomorrow" means tomorrow, even if the time is still ahead today
    ("remind me tomorrow at 9 am to call mom", datetime(2026, 12, 17, 9, 0)),
    ("remind me tomorrow at 9 to pay the bill", datetime(2026, 12, 17, 9, 0)),
    ("remind me day after tomorrow at 10 am", datetime(2026, 12, 18, 10, 0)),
    # words that say which half of the day
    ("remind me at 9 tonight to lock up", datetime(2026, 12, 16, 21, 0)),
    ("remind me at 7 in the evening to walk", datetime(2026, 12, 16, 19, 0)),
    ("remind me at 3 this afternoon", datetime(2026, 12, 16, 15, 0)),
    ("remind me tomorrow morning at 6 to run", datetime(2026, 12, 17, 6, 0)),
    ("remind me at 12 tonight", datetime(2026, 12, 17, 0, 0)),
    # alarms are in the morning unless you say otherwise
    ("wake me up at 7", datetime(2026, 12, 17, 7, 0)),
    # a "for 2 hours" inside the message is not the time
    ("remind me at 5 pm to study for 2 hours", datetime(2026, 12, 16, 17, 0)),
    ("remind me to stretch for 5 minutes at 3 pm", datetime(2026, 12, 16, 15, 0)),
    ("remind me to pay for 2 tickets at 5 pm", datetime(2026, 12, 16, 17, 0)),
])
def test_day_and_half_of_day(said, expected):
    when, _, _ = reminders.find_time(said, MORNING)
    assert when == expected


@pytest.mark.parametrize("said, message", [
    ("remind me tomorrow at 9 am to call mom", ("to", "call mom")),
    ("remind me at 5 pm to study for 2 hours", ("to", "study for 2 hours")),
    ("remind me at 7 in the evening to walk the dog", ("to", "walk the dog")),
])
def test_day_words_are_not_in_the_message(said, message):
    _, rest, _ = reminders.find_time(said, MORNING)
    assert reminders.find_message(rest) == message


@pytest.mark.parametrize("said", [
    "remind me to call mom",        # no time at all
    "set a timer for 7",            # 7 what?
    "remind me at 25:00",           # not a real time
    "remind me at 13 pm",
])
def test_no_time(said):
    assert reminders.find_time(said, NOW) is None


def test_message_is_said_back_from_homeboys_side():
    _, rest, _ = reminders.find_time("remind me to call my mom at 5:30 pm", NOW)
    assert reminders.find_message(rest) == ("to", "call your mom")


def test_timer_has_no_message():
    _, rest, _ = reminders.find_time("set a timer for 5 minutes", NOW)
    assert reminders.find_message(rest) == ("", "")


def test_set_list_cancel():
    reply = reminders.set_reminder("remind me in 20 minutes to drink water", now=NOW)
    assert reply.say == "Okay, I'll remind you in 20 minutes to drink water."

    reply = reminders.set_reminder("remind me at 5:30 pm to call my mom", now=NOW)
    assert reply.say == "Okay, I'll remind you tomorrow at 5:30 PM to call your mom."

    reply = reminders.set_reminder("set a timer for 5 minutes", now=NOW)
    assert reply.say == "Timer set, done in 5 minutes."

    reply = reminders.set_reminder("wake me up at 7", now=NOW)
    assert reply.say == "Alarm set tomorrow at 7:00 AM."

    assert "You have 4 reminders" in reminders.list_reminders(now=NOW).say

    # "cancel my timer" cancels only the timer, not the reminders
    reply = reminders.cancel_reminders("timer", every=False)
    assert reply.say == "Cancelled your timer. You still have 3 more."
    reply = reminders.cancel_reminders("alarm", every=True)
    assert reply.say == "Cancelled your alarm. You still have 2 more."
    assert reminders.cancel_reminders("timer", every=True).say == "You don't have any timers to cancel."
    assert reminders.cancel_reminders("reminder", every=True).say == "Cancelled 2 reminders."
    assert reminders.list_reminders(now=NOW).say == "You don't have any timers or reminders."


def test_cancel_one_cancels_the_newest():
    reminders.set_reminder("remind me in 10 minutes to stretch", now=NOW)
    reminders.set_reminder("remind me in 20 minutes to drink water", now=NOW + timedelta(seconds=1))
    reply = reminders.cancel_reminders("reminder", every=False)
    assert reply.say == "Cancelled your reminder to drink water. You still have 1 more."


def test_asks_when_there_is_no_time():
    reply = reminders.set_reminder("remind me to call mom", now=NOW)
    assert reply.say == "When should I remind you?"
    assert reply.needs_answer
    assert reminders.list_reminders().say == "You don't have any timers or reminders."


def test_too_far_ahead():
    reply = reminders.set_reminder("remind me in 2000 hours to renew", now=NOW)
    assert reply.say == "I can only set reminders up to 30 days ahead."
    assert reminders.list_reminders().say == "You don't have any timers or reminders."


def test_reminders_go_off_at_their_time():
    said = []
    reminders.on_due = said.append
    try:
        reminders.set_reminder("set a timer for 5 minutes", now=NOW)
        reminders.set_reminder("remind me in 10 minutes to stretch", now=NOW)
        reminders.check_due(NOW + timedelta(minutes=4))
        assert said == []                          # not yet
        reminders.check_due(NOW + timedelta(minutes=5))
        assert said == ["Hey, time's up! Your timer for 5 minutes is done."]
        reminders.check_due(NOW + timedelta(hours=1))  # long after (the laptop was asleep)
        assert said[1] == "Hey, reminder: stretch."
        reminders.check_due(NOW + timedelta(hours=2))
        assert len(said) == 2                      # each one goes off only once
    finally:
        reminders.on_due = reminders._print_it


def restart_homeboy(now):
    """Pretend Homeboy was closed and opened again: memory is wiped, the database stays."""
    with reminders._lock:
        reminders._reminders.clear()
    said = []
    reminders.on_due = said.append
    try:
        reminders.load_saved(now=now)
    finally:
        reminders.on_due = reminders._print_it
    return said


def test_reminders_survive_a_restart():
    reminders.set_reminder("set a timer for 5 minutes", now=NOW)
    reminders.set_reminder("remind me tomorrow at 9 am to pay the bill", now=NOW)
    said = restart_homeboy(now=NOW + timedelta(minutes=1))
    assert said == []  # nothing was missed
    assert "You have 2 reminders" in reminders.list_reminders(now=NOW).say


def test_cancelled_reminder_stays_cancelled_after_restart():
    reminders.set_reminder("set a timer for 5 minutes", now=NOW)
    reminders.set_reminder("remind me in 2 hours to stretch", now=NOW)
    reminders.cancel_reminders("timer", every=True)
    restart_homeboy(now=NOW)
    assert reminders.list_reminders(now=NOW).say.startswith("You have 1 reminder: stretch")


def test_reminder_that_went_off_does_not_come_back():
    said = []
    reminders.on_due = said.append
    try:
        reminders.set_reminder("set a timer for 5 minutes", now=NOW)
        reminders.check_due(NOW + timedelta(minutes=5))
    finally:
        reminders.on_due = reminders._print_it
    assert len(said) == 1
    assert restart_homeboy(now=NOW + timedelta(hours=1)) == []
    assert reminders.list_reminders().say == "You don't have any timers or reminders."


def test_missed_while_closed_is_said_once():
    reminders.set_reminder("set a timer for 5 minutes", now=NOW)
    reminders.set_reminder("remind me at 11 pm to call mom", now=NOW)
    reminders.set_reminder("remind me in 3 days to water the plants", now=NOW)
    # Homeboy was closed, and opened again the next morning.
    said = restart_homeboy(now=datetime(2026, 12, 17, 8, 0))
    assert said == ["While I was off, you missed your timer for 5 minutes yesterday at 10:55 PM; "
                    "and your reminder to call mom yesterday at 11:00 PM."]
    assert reminders.list_reminders(now=NOW).say.startswith("You have 1 reminder: water the plants")
    assert restart_homeboy(now=datetime(2026, 12, 17, 8, 5)) == []  # said only once


def test_reminder_in_weeks():
    reply = reminders.set_reminder("remind me in 2 weeks to renew the gym", now=NOW)
    assert reply.say == "Okay, I'll remind you in 14 days to renew the gym."


def test_cancelled_reminder_never_goes_off():
    said = []
    reminders.on_due = said.append
    try:
        reminders.set_reminder("set a timer for 5 minutes", now=NOW)
        reminders.cancel_reminders("timer", every=True)
        reminders.check_due(NOW + timedelta(hours=1))
        assert said == []
    finally:
        reminders.on_due = reminders._print_it


# ----- Opening apps and websites -----

@pytest.mark.parametrize("said, opens", [
    ("notepad", "open app Notepad"),
    ("chrome", "open app Google Chrome"),
    ("vs code", "open app Visual Studio Code"),
    ("calculator", "open app Calculator"),
    ("whatsapp", "open app WhatsApp"),              # the app, not the website
    ("google", "open website https://www.google.com"),  # the website, not Chrome
    ("youtube", "open website https://www.youtube.com"),
    ("github.com", "open website https://github.com"),
    ("github dot com", "open website https://github.com"),
])
def test_open(said, opens):
    apps.open_thing(said)
    assert base.done == [opens]


@pytest.mark.parametrize("said", ["zoom", "door", "xyzabc", "desktop", "editor", "drive", "game"])
def test_open_unknown_does_nothing(said):
    # One vague word must not open an app that merely contains it
    # ("desktop" is not "Docker Desktop", "editor" is not "Registry Editor").
    reply = apps.open_thing(said)
    assert reply.say == f"I couldn't find {said} on your PC."
    assert base.done == []


# ----- Media and volume -----

def test_media_keys():
    pc.media("next")
    pc.media("play_pause")
    pc.media("stop")
    assert base.done == ["press media key next", "press media key play_pause", "press media key stop"]


def test_volume_stays_between_0_and_100():
    pc.set_volume(150)
    pc.set_volume(-20)
    assert base.done == ["set volume to 100", "set volume to 0"]


def test_volume_up_reads_the_real_volume():
    start = pc.get_volume()  # reading is safe; only setting is pretend
    pc.change_volume("up")
    assert base.done == [f"set volume to {min(100, start + 10)}"]


def test_time_and_date_answers():
    assert pc.time_now().say.startswith("It's ")
    assert pc.date_today().say.startswith("Today is ")


@pytest.mark.parametrize("said, expected", [
    # "at 12" without am/pm used to crash
    ("remind me at 12 to eat", datetime(2026, 12, 16, 12, 0)),           # at 8 AM: noon comes first
    ("remind me tomorrow at 12 to eat", datetime(2026, 12, 17, 12, 0)),  # tomorrow at 12 = noon
    # day words inside the message don't change the day
    ("remind me at 5 pm to prepare for tomorrow's meeting", datetime(2026, 12, 16, 17, 0)),
    ("remind me at 7 to book a table for tonight", datetime(2026, 12, 16, 19, 0)),
    # two day phrases in a row, and "tomorrow" right after "remind me"
    ("remind me tomorrow in the afternoon at 3", datetime(2026, 12, 17, 15, 0)),
    ("remind me tomorrow to call mom at 5 pm", datetime(2026, 12, 17, 17, 0)),
    ("remind me in 2 days to renew", datetime(2026, 12, 18, 8, 0)),
])
def test_review_round_two_times(said, expected):
    when, _, _ = reminders.find_time(said, MORNING)
    assert when == expected


@pytest.mark.parametrize("said, message", [
    ("remind me at 5 pm to prepare for tomorrow's meeting", ("to", "prepare for tomorrow's meeting")),
    ("remind me at 7 to book a table for tonight", ("to", "book a table for tonight")),
    ("remind me in 10 minutes to call mom tomorrow", ("to", "call mom tomorrow")),
    ("remind me tomorrow to call mom at 5 pm", ("to", "call mom")),
])
def test_day_words_in_the_message_stay(said, message):
    _, rest, _ = reminders.find_time(said, MORNING)
    assert reminders.find_message(rest) == message


def test_answers_say_the_time_the_way_it_was_asked():
    assert reminders.set_reminder("remind me at 5 pm", now=MORNING).say == "Alarm set at 5:00 PM."
    assert (reminders.set_reminder("set a timer for 10 minutes to check the oven", now=MORNING).say
            == "Okay, I'll remind you in 10 minutes to check the oven.")
    assert "an alarm" in reminders.list_reminders(now=MORNING).say


@pytest.mark.parametrize("seconds, said", [
    (2 * 3600 - 8, "2 hours"),               # "in 2 hours", asked 8 seconds later
    (4 * 60 + 52, "5 minutes"),
    (75, "1 minute and 15 seconds"),         # almost there: the seconds matter
    (40, "40 seconds"),
    (86400 - 3, "1 day"),
    (3 * 86400 + 5 * 3600 + 20 * 60, "3 days and 5 hours"),
])
def test_time_left_is_rounded(seconds, said):
    assert reminders._roughly(seconds) == said


def test_your_words_stay_out_of_the_log(caplog, monkeypatch):
    caplog.set_level("INFO")
    def use_it():
        caplog.clear()
        router.understand("remind me in 10 minutes to call the zebra doctor")
        reminders.set_reminder("remind me in 10 minutes to call the zebra doctor", now=NOW)
        reminders.on_due, before = (lambda text: None), reminders.on_due
        reminders.check_due(NOW + timedelta(minutes=11))
        reminders.on_due = before
        base.act("open website zebra.com", lambda: None)
        return caplog.text

    log = use_it()
    assert "zebra" not in log
    assert "reminder_set" in log and "reminder due" in log  # but it still shows what happened

    storage.save_setting("log_what_you_say", True)  # the switch on the Settings page
    try:
        assert "zebra" in use_it()
        caplog.clear()
        router.understand("remind me in 10 minutes that my pin is 4821")
        base.act("say my pin is 4821", lambda: None)  # secrets stay out even then
        assert "4821" not in caplog.text
    finally:
        storage.save_setting("log_what_you_say", False)


def test_a_reminder_is_said_even_if_the_database_is_down(monkeypatch):
    said = []
    monkeypatch.setattr(reminders, "on_due", said.append)
    reminders.set_reminder("remind me in 10 minutes to take the medicine", now=NOW)
    def broken(gone):
        raise psycopg.OperationalError("server closed the connection")
    with monkeypatch.context() as without_database:
        without_database.setattr(reminders, "_delete", broken)
        reminders.check_due(NOW + timedelta(minutes=11))
    assert said == ["Hey, reminder: take the medicine."]
