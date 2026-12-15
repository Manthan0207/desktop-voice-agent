"""Homeboy voice assistant. Run with:  uv run assistant.py

How it works:
  1. Sleep: wait until someone says "homeboy".
  2. Wake up: answer questions, one after another.
     While Homeboy is answering, just start talking to interrupt it
     (or press any key in this window).
  3. Go back to sleep after silence, or when you say "bye".
"""
import threading
import time
import winsound

from homeboy import config
from homeboy.interrupt import clear_interrupts, user_interrupted
from homeboy.llm import stream_reply, warm_up
from homeboy.phrases import find_wake_word, is_goodbye
from homeboy.barge_in import RATE
from homeboy.speaker import Speaker
from homeboy.stt import calibrate, listen, transcribe


def load_offline_detector():
    """Try to start the offline wake word detector (wakeword.py).

    Returns None if it can't start (for now: no Picovoice key), and then
    Homeboy listens for the wake word with Google instead.
    """
    try:
        from homeboy.wakeword import WakeWordDetector
        return WakeWordDetector()
    except Exception as error:
        print(f"[wake] offline wake word is off ({error}). Using Google to hear it.")
        return None


def wait_for_wake_word(detector) -> str:
    """Sleep until someone says the wake word.

    Returns whatever they said after the wake word ("" if nothing).
    """
    # Offline detector: wait for it, then beep so they know to start talking.
    if detector is not None:
        detector.wait()
        winsound.Beep(880, 120)
        return ""

    # Google: transcribe everything we hear and look for "homeboy" in it.
    while True:
        heard = listen(wait_seconds=None, max_seconds=6)
        if not heard:
            continue

        after_wake_word = find_wake_word(heard)
        if after_wake_word is not None:
            return after_wake_word
        # They said something, but not to us. Keep sleeping.


def answer_out_loud(history: list[tuple[str, str]], speaker: Speaker) -> tuple[str, str]:
    """Ask the LLM and speak its answer while it's still being written.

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
        for sentence in stream_reply(history):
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
    if audio is None:
        return ""
    said = transcribe(audio, RATE)

    # If they said "homeboy, ..." to interrupt, keep only the part after it.
    after_wake_word = find_wake_word(said)
    return after_wake_word if after_wake_word is not None else said


def have_conversation(history: list[tuple[str, str]], question: str,
                      speaker: Speaker, wake_word: str, greet: bool) -> None:
    """Answer questions until the user goes quiet or says goodbye.

    history:   the conversation so far. New messages are added to it.
    question:  what they said right after the wake word ("" if nothing).
    speaker:   used to talk.
    wake_word: the word that wakes Homeboy, used in the goodbye message.
    greet:     say hello first if they only said the wake word.
    """
    if greet and not question:
        speaker.say_and_wait(config.GREETING)

    mishears = 0  # times in a row we couldn't understand them

    while True:
        # Listen for the next question (unless we already have one).
        if not question:
            print("(listening...)")
            question = listen(wait_seconds=config.IDLE_TIMEOUT, max_seconds=15)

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
        print(f"You: {question}")

        if is_goodbye(question):
            speaker.say_and_wait(config.FAREWELL.format(wake_word=wake_word))
            return

        history.append(("user", question))
        answer, question = answer_out_loud(history, speaker)
        history.append(("assistant", answer))
        # question is now what they said while interrupting, or "" to listen for the next one.


def main() -> None:
    detector = load_offline_detector()
    # The built-in fallback word is used until the "homeboy" model exists.
    wake_word = detector.name if detector else config.WAKE_WORD

    speaker = Speaker()
    history: list[tuple[str, str]] = []  # remembered until you close the program

    calibrate()  # measure room noise once, so the first question isn't cut off
    warm_up()    # load the LLM now, so the first answer is fast
    print(f"Homeboy is running. Say '{wake_word}' to wake me up. Ctrl+C to quit.")

    try:
        while True:
            try:
                question = wait_for_wake_word(detector)
                print("(woke up)")
                # The offline detector already beeped, so no spoken greeting needed.
                have_conversation(history, question, speaker, wake_word, greet=detector is None)
                print(f"(sleeping, say '{wake_word}' to wake me)")

            except KeyboardInterrupt:
                raise  # Ctrl+C: let it stop the program

            except Exception as error:
                # A mic or internet hiccup shouldn't kill Homeboy. Log it and keep going.
                print(f"[error] {error}")
                time.sleep(2)
    finally:
        if detector is not None:
            detector.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nBye!")
