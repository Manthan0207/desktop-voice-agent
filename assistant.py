"""Homeboy voice assistant. Run with:  uv run assistant.py

How it works:
  1. Sleep: wait until someone says "homeboy".
  2. Wake up: answer questions, one after another.
  3. Go back to sleep after silence, or when you say "bye".
"""
import time
import winsound

from homeboy import config
from homeboy.llm import stream_reply, warm_up
from homeboy.phrases import find_wake_word, is_goodbye
from homeboy.stt import calibrate, listen
from homeboy.tts import speak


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


def have_conversation(history: list[tuple[str, str]], question: str,
                      wake_word: str, greet: bool) -> None:
    """Answer questions until the user goes quiet or says goodbye.

    history:  the conversation so far. New messages are added to it.
    question: what they said right after the wake word ("" if nothing).
    wake_word: the word that wakes Homeboy, used in the goodbye message.
    greet:    say hello first if they only said the wake word.
    """
    if greet and not question:
        speak(config.GREETING)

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
                    speak(config.GIVE_UP)
                    return
                speak(config.DIDNT_HEAR)
                continue

        mishears = 0
        print(f"You: {question}")

        if is_goodbye(question):
            speak(config.FAREWELL.format(wake_word=wake_word))
            return

        # Ask the LLM, and say each sentence of the answer as soon as it's ready.
        history.append(("user", question))
        sentences_said = []
        for sentence in stream_reply(history):
            speak(sentence)
            sentences_said.append(sentence)
        history.append(("assistant", " ".join(sentences_said)))

        question = ""  # done with this one, listen for the next


def main() -> None:
    detector = load_offline_detector()
    # The built-in fallback word is used until the "homeboy" model exists.
    wake_word = detector.name if detector else config.WAKE_WORD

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
                have_conversation(history, question, wake_word, greet=detector is None)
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
