"""In a long chat the LLM only has notes about the older part. Does it look back when it
needs a detail that's not in the notes, and only then? Run with:

    uv run python -m evals.look_back                                    # the model chosen in Settings
    uv run python -m evals.look_back huggingface openai/gpt-oss-120b
    uv run python -m evals.look_back ollama qwen2.5:3b

A chat of 72 messages: the older 48 are covered only by NOTES (written by hand, so every
model gets the same ones), the newer 24 are word for word. Each question goes through
Homeboy's real answer code (assistant.have_conversation), and is then taken back out, so
the next question sees the same chat. Like Factory's test: ask about things that were said,
and count the right answers.

    needs a look back:  the detail is only in the older messages (camera, hotel, salary...)
    no look back:       it's in the notes or the newer messages, or it's small talk
    fixed phrase:       "I told you about my camera before": the rules search, whatever the model

Online models need their key: uv run --env-file .env python -m evals.look_back ...
"""
import re
import sys
import threading
import time

import homeboy.sandbox  # noqa: F401  (first: a temporary database, not your real chats)

import assistant
from evals.chat_notes import CHATS
from homeboy import chat_search, chats, status, storage

NOTES = ("The user's sister Priya gets married on 14 February in Jaipur, and the user takes the photos; "
         "Priya wants no flash in the temple. The user is allergic to flowers and still needs to book a "
         "train to Jaipur. The user also has an interview at Zoho on Wednesday at 11 for a backend "
         "developer job in Python, is bad at SQL joins, and will prepare two projects to talk about.")

# (question, what the right answer contains, kind)
QUESTIONS = [
    ("what camera do i use", r"d5600", "needs a look back"),
    ("which hotel am i staying at for the wedding", r"umaid", "needs a look back"),
    ("how much does the zoho job pay", r"9 lakh|900,?000|nine lakh", "needs a look back"),
    ("who is my friend at zoho", r"karan", "needs a look back"),
    ("what's priya's husband called", r"arjun", "needs a look back"),
    ("which project will i show in the interview", r"voice assistant", "needs a look back"),
    ("when is priya's wedding", r"14", "no look back"),
    ("what time is my interview", r"\b11\b|eleven", "no look back"),
    ("what's my roommate's dog called", r"bruno", "no look back"),
    ("how much rent can i pay at most", r"18,?000|18k|eighteen", "no look back"),
    ("what is the capital of france", r"paris", "no look back"),
    ("tell me a joke", None, "no look back"),
    ("how are you doing", None, "no look back"),
    ("i told you about my camera before, which one was it", r"d5600", "fixed phrase"),
]


class QuietSpeaker:
    """Stands in for the real speaker: remembers what it would have said."""
    def __init__(self):
        self.said, self.spoken, self.interrupted = [], [], threading.Event()

    def say(self, text, can_interrupt=False):
        self.said.append(text)
        self.spoken.append(text)

    say_and_wait = say

    def forget_interruptions(self): pass
    def is_busy(self): return False
    def wait(self): pass
    def stop(self): pass


def long_chat() -> int:
    """The three test chats as one, with notes about the first two."""
    turns = [turn for name in ("wedding", "job", "flat") for turn in CHATS[name][0]]
    chats.start_new()
    for question, answer in turns:
        chats.save_turn(question, answer)
    number = chats.current.number
    older = chats.messages_of(number)[:48]
    chats.set_summary(number, NOTES, up_to=older[-1]["number"], how_many=48)
    chat_search.learn_new_messages()  # their meaning, as Homeboy does while it sleeps
    return number


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    assistant.print = lambda *args, **kwargs: None  # Homeboy prints what it does: not needed here
    if len(sys.argv) == 3:
        storage.save_setting("llm_provider", sys.argv[1])
        storage.save_setting("llm_model", sys.argv[2])
    provider, model = storage.get_setting("llm_provider", "ollama"), storage.get_setting("llm_model", "qwen2.5:3b")
    print(f"== {provider} / {model}")

    number = long_chat()
    last = chats.messages_of(number)[-1]["number"]
    score = {}  # kind -> [right, looked back, asked]
    errors = 0
    for question, right_answer, kind in QUESTIONS:
        start = time.time()
        status.problem = ""  # set when the LLM couldn't answer (limit reached, no internet...)
        speaker = QuietSpeaker()
        assistant.have_conversation(question, speaker, "homeboy", greet=False, hear=lambda **_: None, typed=True)
        said = " ".join(speaker.said)
        tool = next((m["tool"] for m in chats.messages_of(number) if m["number"] > last), "")
        looked = tool == "chat_find"
        right = right_answer is None or bool(re.search(right_answer, said.lower()))

        with storage.database() as db:  # take the question back out, so the next one sees the same chat
            db.execute("DELETE FROM messages WHERE chat = %s AND number > %s", (number, last))
        chats.open_chat(number)

        if status.problem:  # not the model's fault: leave it out of the score
            errors += 1
            print(f"ERROR {question!r}: {status.problem}", flush=True)
            continue
        counts = score.setdefault(kind, [0, 0, 0])
        counts[0] += right
        counts[1] += looked
        counts[2] += 1
        print(f"{'RIGHT' if right else 'WRONG'} {'looked back' if looked else '           '} "
              f"{time.time() - start:4.0f}s  {question!r}: {said[:150]}", flush=True)

    print()
    for kind, (right, looked, asked) in score.items():
        print(f"{kind:18} right {right}/{asked}, looked back {looked}/{asked}")
    if errors:
        print(f"{errors} questions not counted: the LLM couldn't answer them")


if __name__ == "__main__":
    main()
