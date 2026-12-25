"""Homeboy voice assistant. Run with:

    uv run assistant.py          talk to it
    uv run assistant.py --type   type instead of talking (it still answers out loud)

With no terminal window (this is how "Start with Windows" in the tray menu runs it):

    .venv\\Scripts\\pythonw.exe assistant.py

While it runs, its face is in the tray, next to the clock (see tray.py).

How it works:
  1. Sleep: wait until someone says "homeboy".
  2. Wake up: answer questions, one after another.
     Commands like "open Spotify" or "set a timer for 5 minutes" are done by
     tools (see router.py). Everything else is answered by the LLM.
     While Homeboy is answering, just start talking to interrupt it
     (or press any key in this window).
  3. Go back to sleep after silence, or when you say "bye".
"""
import argparse
import inspect
import logging
import queue
import threading
import time
import winsound
from logging.handlers import RotatingFileHandler

import psycopg

from homeboy import chats, config, startup, status, storage
from homeboy.barge_in import RATE
from homeboy.interrupt import clear_interrupts, user_interrupted
from homeboy.llm import ask_in_background, chat_size, notes_words, room_for_chat, stream_reply, warm_up
from homeboy.phrases import find_wake_word, is_goodbye, is_yes
from homeboy.router import Command, tidy, understand
from homeboy.speaker import Speaker
from homeboy.stt import calibrate, listen, transcribe
from homeboy.tools import TOOLS, apps, must_ask_first, reminders
from homeboy.tools.base import Result, may_log_words, private
from homeboy.tidy_chats import tidy_current, tidy_up
from homeboy.tray import Tray

log = logging.getLogger("homeboy")


def load_offline_detector():
    """Try to start the offline wake word detector (wakeword.py).

    Returns None if it can't start (for example the model couldn't be
    downloaded), and then Homeboy listens for the wake word with Google instead.
    """
    try:
        from homeboy.wakeword import WakeWordDetector
        return WakeWordDetector()
    except Exception as error:
        print(f"[wake] offline wake word is off ({error}). Using Google to hear it.")
        log.warning("offline wake word is off (%s), using Google to hear it", error)
        return None


def show_it_woke_up() -> None:
    """The wake word was heard: beep, and open the eyes of the tray icon.

    It doesn't wait for the beep to finish, so the mic keeps recording meanwhile.
    """
    status.doing = "listening"
    threading.Thread(target=winsound.Beep, args=(880, 120), daemon=True).start()


def question_in(recording: bytes) -> str:
    """Turn the offline detector's recording ("homeboy, what time is it") into
    the question ("what time is it"). "" if only the wake word was said."""
    if not recording:
        return ""  # just "homeboy": the conversation listens for the question
    heard = transcribe(recording, RATE)
    after_wake_word = find_wake_word(heard)
    # Google may not write the wake word ("hello boy, ..."): then keep it all.
    return after_wake_word if after_wake_word is not None else heard


def wait_for_wake_word(detector) -> str | None:
    """Sleep until someone says the wake word.

    Returns whatever they said after the wake word ("" if nothing),
    or None if the mic was muted meanwhile.
    """
    # Offline detector: it beeps the moment it hears the wake word, and records
    # what's said with it ("homeboy, what time is it" in one breath works).
    if detector is not None:
        recording = detector.wait(on_heard=show_it_woke_up)
        return None if status.muted.is_set() or recording is None else question_in(recording)

    # Google: transcribe everything we hear and look for "homeboy" in it.
    while not status.muted.is_set():
        heard = listen(wait_seconds=None, max_seconds=6)
        if not heard:
            continue

        after_wake_word = find_wake_word(heard)
        if after_wake_word is not None:
            return after_wake_word
        # They said something, but not to us. Keep sleeping.
    return None


def wait_until_unmuted(speaker: Speaker) -> None:
    """The mic is muted: close it, and wait. Reminders are still said."""
    speaker.set_mic(False)
    while status.muted.is_set():
        time.sleep(0.1)
    speaker.set_mic(True)


class ReminderBell:
    """Says reminders out loud, but only at moments when that's safe.

    Reminders come due on a background thread. Saying them right away could go
    wrong: in the middle of an answer they'd get mixed into it (and lost if you
    interrupt), and while Homeboy listens for your question it would hear
    itself and answer its own reminder. So they wait in a queue, and are said:
      - right away, while Homeboy is asleep or waiting for you to type, or
      - in a conversation, just before Homeboy listens again.
    """

    def __init__(self, speaker: Speaker) -> None:
        self.speaker = speaker
        self.waiting = queue.Queue()
        self.safe_now = threading.Event()  # set while it's fine to speak at once
        self.lock = threading.Lock()        # one ring at a time

    def on_due(self, text: str) -> None:
        """Called by reminders.py (on its own thread) when a reminder is due."""
        self.waiting.put(text)
        if self.safe_now.is_set():
            self.ring(only_if_safe=True)

    def ring(self, only_if_safe: bool = False) -> None:
        """Say every reminder that's waiting, with a beep first so it gets attention.

        only_if_safe: check again, once we have the lock, that it's still safe.
        (Homeboy may have started listening in the moment in between.)
        """
        with self.lock:
            if only_if_safe and not self.safe_now.is_set():
                return  # they stay waiting, and are said before the next listen
            while not self.waiting.empty():
                text = self.waiting.get()
                winsound.Beep(988, 150)
                winsound.Beep(1319, 200)
                self.speaker.say_and_wait(text)

    def quiet_from_now(self) -> None:
        """Homeboy is about to listen or answer: no more ringing at once.

        Waits for a reminder that's being said right now to finish first.
        """
        self.safe_now.clear()
        with self.lock:
            pass


def hear_by_voice(wait_seconds: float | None = 5, max_seconds: float | None = 10) -> str | None:
    """Listen for what the user says next (see stt.listen for what it returns)."""
    print("(listening...)")
    return listen(wait_seconds=wait_seconds, max_seconds=max_seconds)


def hear_by_typing(wait_seconds=None, max_seconds=None) -> str:
    """Typing mode: read what the user types instead. Waits as long as needed."""
    while True:
        try:
            typed = input("> ").strip()
        except EOFError:  # the input was closed: treat it like Ctrl+C
            raise KeyboardInterrupt
        if typed:
            return typed


def answer_out_loud(history: list[tuple[str, str]], speaker: Speaker,
                    facts: str = "", picked: list | None = None) -> tuple[str, str]:
    """Ask the LLM and speak its answer while it's still being written.

    facts: information a tool looked up (weather, search results) for the LLM
           to answer from. "" for a normal question.

    The user can interrupt at any time, by talking over Homeboy or pressing a key.
    Then Homeboy stops talking and stops writing the answer.

    Returns two things:
        the answer's text, to save in the conversation history,
        what the user said when they interrupted ("" if they didn't, or we
        couldn't make it out).
    """
    sentences = []
    stopped = False
    # The lock makes sure "stop" and "say the next sentence" never happen at the same time.
    # Without it, one last sentence could slip through right after the user interrupted.
    lock = threading.Lock()

    def write_answer() -> None:
        # Runs in the background: hand each new sentence to the speaker.
        for sentence in stream_reply(history, facts, picked):
            with lock:
                if stopped:
                    return
                sentences.append(sentence)
                speaker.say(sentence, can_interrupt=True)

    speaker.spoken.clear()           # start tracking what the user actually hears
    speaker.forget_interruptions()   # ignore anything from before this answer
    clear_interrupts()               # ignore keys pressed before the answer started
    writer = threading.Thread(target=write_answer, daemon=True)
    writer.start()

    # Wait until the answer is fully written and spoken, unless the user interrupts.
    while writer.is_alive() or speaker.is_busy():
        by_voice = speaker.interrupted.is_set()
        if by_voice or user_interrupted():
            with lock:
                stopped = True
                speaker.stop()
            print("(interrupted)")
            # Save only what was actually said out loud, and tell the LLM it
            # was cut off, so its next answer makes sense.
            answer = " ".join(speaker.spoken) + " [the user interrupted me here]"
            question = what_they_said(speaker) if by_voice else ""
            return answer, question
        time.sleep(0.05)

    return " ".join(sentences), ""


def what_they_said(speaker: Speaker) -> str:
    """After the user talked over Homeboy: turn their words into text."""
    audio = speaker.get_interruption()  # waits until they finish talking
    if not audio:
        return ""
    said = transcribe(audio, RATE)

    # If they said "homeboy, ..." to interrupt, keep only the part after it.
    after_wake_word = find_wake_word(said)
    return after_wake_word if after_wake_word is not None else said


def run_tool(name: str, details: dict) -> Result:
    """Run a tool. If it fails, say sorry instead of crashing."""
    try:
        return TOOLS[name].run(**details)
    except Exception as error:
        log.error("tool %s failed: %s", name, type(error).__name__,
                  exc_info=may_log_words())  # the full error may contain your words
        print(f"[tool] {name} failed: {error}")
        return Result(say="Sorry, that didn't work.")


def answer_the_question(command: Command, reply: str) -> Result:
    """Run the tool again with the user's answer added: "remind me to call mom" + "in 10 minutes".

    People often answer with just "10 minutes" or "5 pm", so if that alone
    doesn't work, try it as "in 10 minutes" and then as "at 5 pm".
    Tools without a "text" detail asked a yes/no question ("Should I replace it?"):
    they get the reply as `answer`.
    """
    if "text" not in command.details:
        return run_tool(command.tool, dict(command.details, answer=reply))
    for joining_word in ("", "in ", "at "):
        details = dict(command.details, text=f"{command.details['text']} {joining_word}{reply}")
        result = run_tool(command.tool, details)
        if not result.needs_answer:
            return result
    return Result(say="Sorry, I still didn't get that. Let's try again later.")


def spoken(value) -> str:
    """A tool detail as words for a question: True -> "on", "play_pause" -> "play pause"."""
    if isinstance(value, bool):
        return "on" if value else "off"
    return str(value).replace("_", " ")


def command_from_llm(call: dict) -> Command | None:
    """Turn the LLM's tool pick into a Command, or None if it doesn't fit the tool.

    It's marked unsure, so Homeboy asks first ("Open Spotify?"), unless the tool
    is harmless or the Settings page says this LLM may act without asking.
    """
    name, details = call["name"], call["args"]
    if name not in TOOLS:
        return None
    try:
        inspect.signature(TOOLS[name].run).bind(**details)  # the right inputs for that tool?
    except TypeError:
        log.info("llm picked %s with wrong inputs %s", name, private(details))
        return None
    log.info("llm picked %s %s", name, private(details))
    may_act = TOOLS[name].harmless or storage.get_setting("llm_acts_without_asking", False)
    return Command(name, details, unsure=not may_act)


def use_tool(command: Command, history: list[tuple[str, str]], speaker: Speaker,
             hear) -> tuple[str, str] | None:
    """Do what the router picked, and say how it went.

    Returns the same as answer_out_loud: (answer, what they said if they interrupted).
    Returns None if Homeboy wasn't sure what they meant and they said no when
    asked, or if the tool wasn't needed. Then the LLM should answer instead.
    """
    tool = TOOLS[command.tool]

    # Ask first if the router or the LLM was only guessing, or if the tool is risky.
    if command.unsure or must_ask_first(command.tool, command.details):
        action = tool.description.format(**{name: spoken(value) for name, value in command.details.items()})
        speaker.say_and_wait(action[0].upper() + action[1:] + "?")  # "Play it cool on YouTube?"
        reply = hear(wait_seconds=6, max_seconds=5)
        if not is_yes(reply):
            log.info("user said no to %s", command.tool)
            if command.unsure:
                return None  # we guessed wrong: let the LLM answer what they said
            speaker.say_and_wait("Okay, I won't.")
            return "Okay, I won't.", ""

    if tool.looks_up:
        speaker.say("One sec.")  # said while the tool goes online

    result = run_tool(command.tool, command.details)

    # The tool needs one more thing ("When should I remind you?"): ask, then try again.
    if result.needs_answer:
        speaker.say_and_wait(result.say)
        reply = hear(wait_seconds=8, max_seconds=8)
        if not reply:
            return result.say, ""
        result = answer_the_question(command, tidy(reply))

    if result.facts:
        return answer_out_loud(history, speaker, facts=result.facts)
    if not result.say:
        return None
    speaker.say_and_wait(result.say)
    return result.say, ""


def have_conversation(question: str, speaker: Speaker,
                      wake_word: str, greet: bool, hear=hear_by_voice, typed: bool = False) -> None:
    """Answer questions until the user goes quiet or says goodbye.

    Every question and answer is saved in the current chat (see chats.py).

    question:  what they said right after the wake word ("" if nothing).
    speaker:   used to talk.
    wake_word: the word that wakes Homeboy, used in the goodbye message.
    greet:     say hello first if they only said the wake word.
    hear:      how to get the user's next words: by voice, or typed.
    typed:     True in typing mode (what you typed is already on the screen).
    """
    if greet and not question:
        speaker.say_and_wait(config.GREETING)

    mishears = 0  # times in a row we couldn't understand them

    while True:
        # Listen for the next question (unless we already have one).
        if not question:
            question = hear(wait_seconds=config.IDLE_TIMEOUT, max_seconds=15)

            if question is None:  # silence
                print("(no one is talking, going to sleep)")
                return

            if question == "":  # heard something, but couldn't understand it
                mishears += 1
                if mishears >= config.MAX_MISHEARS:
                    speaker.say_and_wait(config.GIVE_UP)
                    return
                speaker.say_and_wait(config.DIDNT_HEAR)
                continue

        mishears = 0
        if not typed:
            print(f"You: {question}")

        if is_goodbye(question):
            speaker.say_and_wait(config.FAREWELL.format(wake_word=wake_word))
            return

        chats.check_current()  # time for a new chat?
        history = chats.for_llm() + [("user", question)]

        # A command for a tool ("open spotify")? Otherwise the LLM answers.
        # 1. The rules: a clear command ("open spotify")?
        command = understand(question)
        outcome = use_tool(command, history, speaker, hear) if command else None

        # 2. No rule matched: the LLM answers, or picks a tool (and Homeboy asks first).
        if outcome is None and command is None:
            picked = []
            outcome = answer_out_loud(history, speaker, picked=picked)
            if picked:  # it picked a tool instead of answering
                llm_command = command_from_llm(picked[0])
                command = llm_command
                outcome = use_tool(command, history, speaker, hear) if command else None

        # 3. You said no to a guess, or the LLM's pick didn't fit: just answer, no tools.
        if outcome is None:
            command = None
            outcome = answer_out_loud(history, speaker)

        # Saved only now, because finding an old chat makes that one the current chat:
        # then this question and its answer belong there. ("New chat" itself isn't worth saving.)
        answer, next_question = outcome
        if command is None or command.tool != "chat_new":
            chats.save_turn(question, answer, command.tool if command else "")
            room = room_for_chat()
            if chat_size(chats.for_llm()) > room:  # too long for the LLM: make notes while you think
                threading.Thread(target=tidy_current, args=(ask_in_background, room, notes_words()),
                                 daemon=True).start()
        question = next_question
        # question is now what they said while interrupting, or "" to listen for the next one.


def main() -> None:
    parser = argparse.ArgumentParser(description="Homeboy voice assistant")
    parser.add_argument("--type", action="store_true", help="type instead of talking")
    typing = parser.parse_args().type

    # Write what Homeboy does (commands, tools, errors) to homeboy.log.
    # Other libraries only get to write problems: the web search one would
    # otherwise log the address of every search, with your words in it.
    log_file = RotatingFileHandler(config.LOG_FILE, maxBytes=config.LOG_FILE_SIZE,
                                   backupCount=config.OLD_LOG_FILES, encoding="utf-8")
    logging.basicConfig(handlers=[log_file], level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    log.setLevel(logging.INFO)

    if not typing and startup.already_running():
        print("Homeboy is already running: look for its face next to the clock.")
        log.info("another Homeboy is already running, so this one stops")
        return

    if typing:  # for testing, in the terminal: no tray icon
        storage.wait_until_ready()
        run(typing=True)
        return

    tray = Tray()
    tray.start()
    try:
        storage.wait_until_ready()
        run()
    except Exception as error:
        # Without a terminal window, the log and a notification are the only signs.
        log.exception("Homeboy stopped because of an error")
        # A RuntimeError is one of our own, clear messages ("Is PostgreSQL running?").
        tray.notify(str(error) if isinstance(error, RuntimeError) else
                    "I had to stop because of an error. It's in homeboy.log.")
        time.sleep(6)  # the notification disappears together with the icon
        raise
    finally:
        tray.stop()


def run(typing: bool = False) -> None:
    """Get everything ready, then sleep, wake up and talk until the program is closed."""
    detector = None if typing else load_offline_detector()
    wake_word = config.WAKE_WORD

    speaker = Speaker()
    chats.delete_old()
    chats.continue_last()  # restarted in the middle of a chat? Then go on with it

    bell = ReminderBell(speaker)
    reminders.on_due = bell.on_due
    reminders.load_saved()  # reminders from last time; missed ones are said before the first listen

    def hear_voice(wait_seconds=5, max_seconds=10):
        bell.ring()  # first say any reminders that came due
        if status.muted.is_set():
            return None  # like silence: the conversation ends
        status.doing = "listening"
        heard = hear_by_voice(wait_seconds, max_seconds)
        status.doing = "thinking"
        return heard

    def hear_typed(wait_seconds=None, max_seconds=None):
        bell.ring()
        bell.safe_now.set()  # while you type, a reminder can be said right away
        try:
            return hear_by_typing()
        finally:
            bell.quiet_from_now()

    apps.start_loading_app_list()  # in the background, so "open X" is ready
    calibrate()  # measure room noise once, so the first question isn't cut off
    warm_up()    # load the LLM now, so the first answer is fast

    if typing:
        print("Homeboy is running in typing mode. Type a question, Ctrl+C to quit.")
    else:
        print(f"Homeboy is running. Say '{wake_word}' to wake me up. Ctrl+C to quit.")

    try:
        while True:
            try:
                if typing:
                    # No wake word needed: every line you type is for Homeboy.
                    have_conversation("", speaker, wake_word, greet=False,
                                      hear=hear_typed, typed=True)
                    continue

                # While asleep, reminders can be said right away.
                status.doing = "sleeping"
                threading.Thread(target=tidy_up, args=(ask_in_background, room_for_chat(), notes_words()),
                                 daemon=True).start()
                bell.ring()
                bell.safe_now.set()
                try:
                    if status.muted.is_set():
                        wait_until_unmuted(speaker)
                    question = wait_for_wake_word(detector)
                finally:
                    bell.quiet_from_now()
                if question is None:
                    continue  # the mic was muted
                print("(woke up)")
                status.doing = "thinking"
                # The offline detector already beeped, so no spoken greeting needed.
                have_conversation(question, speaker, wake_word,
                                  greet=detector is None, hear=hear_voice)
                print(f"(sleeping, say '{wake_word}' to wake me)")

            except KeyboardInterrupt:
                raise  # Ctrl+C: let it stop the program

            except Exception as error:
                # A mic or internet hiccup shouldn't kill Homeboy. Log it and keep going.
                print(f"[error] {error}")
                log.exception("error in the main loop")
                if isinstance(error, psycopg.OperationalError):
                    status.problem = "I can't reach my database. Is PostgreSQL running?"
                time.sleep(2)
    finally:
        if detector is not None:
            detector.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nBye!")
