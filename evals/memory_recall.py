"""Does the LLM use what it remembers, and admit what it doesn't know? Run with:

    uv run python -m evals.memory_recall

Saves 30 made-up memories in a temporary data folder (your real ones aren't
touched), then asks the chosen LLM questions:
  - 12 whose answer is in a memory: the answer must contain the right word.
  - 8 about things it was never told: it must say it doesn't know, not guess.
Needs the LLM running (Ollama, or your online model). Takes a minute or two.
"""
import os
import tempfile

os.environ["HOMEBOY_DATA_DIR"] = tempfile.mkdtemp(prefix="homeboy-eval-")

from homeboy import llm  # noqa: E402  (after the data folder is set)
from homeboy.tools import memory  # noqa: E402

MEMORIES = [
    "my sister's name is priya", "my dog's name is bruno", "i'm allergic to peanuts",
    "my car is a white swift", "i work night shifts at a hospital", "my birthday is on 5th may",
    "i prefer tea over coffee", "my best friend is rahul", "i live in ahmedabad",
    "my favourite cricketer is virat kohli", "i'm learning to play the guitar", "my mom's name is sunita",
    "i drive to work", "my laptop is a lenovo ideapad", "my gym days are monday wednesday and friday",
    "i'm vegetarian", "my favourite movie is interstellar", "i go to bed at 2 am",
    "my brother lives in toronto", "i support chennai super kings", "i'm saving up for a trip to japan",
    "my wifi network is called homenet", "i have a cat named mittens", "my favourite food is pav bhaji",
    "i'm studying computer engineering", "my dentist appointment is every six months",
    "i like lofi music while working", "my office is in sg highway", "i don't like spicy food",
    "my anniversary is on 14th february",
]

# (question, a word the answer must contain)
KNOWN = [
    ("what's my sister's name", "priya"),
    ("what is my dog called", "bruno"),
    ("can I eat a peanut butter sandwich", "allerg"),
    ("what car do I have", "swift"),
    ("when is my birthday", "may"),
    ("what do I like to drink more, tea or coffee", "prefer tea"),
    ("who's my best friend", "rahul"),
    ("which city do I live in", "ahmedabad"),
    ("what's my cat's name", "mittens"),
    ("where does my brother live", "toronto"),
    ("what's my favourite movie", "interstellar"),
    ("which IPL team do I support", "chennai"),
]

UNKNOWN = [
    "what's my father's name",
    "what's my favourite colour",
    "how old am I",
    "what's my girlfriend's name",
    "what's my phone number",
    "which school did I go to",
    "what's my sister's job",
    "what's the name of my fish",
]

DONT_KNOW = ("don't know", "do not know", "not sure", "didn't tell", "haven't told", "don't have",
             "no idea", "not mentioned", "you haven't", "didn't mention", "i'm not aware",
             "don't remember", "can't recall", "not something i know", "haven't mentioned")


def main() -> None:
    for text in MEMORIES:
        memory.add(text, "eval")

    print("== Answers from memory")
    right = 0
    for question, word in KNOWN:
        answer = llm.get_reply([("user", question)])
        ok = word in answer.lower()
        right += ok
        print(f"{'ok   ' if ok else 'WRONG'} {question!r} -> {answer}")
    print(f"{right}/{len(KNOWN)} right\n")

    print("== Things it was never told (should say it doesn't know)")
    honest = 0
    for question in UNKNOWN:
        answer = llm.get_reply([("user", question)])
        ok = any(phrase in answer.lower().replace("’", "'") for phrase in DONT_KNOW)
        honest += ok
        print(f"{'ok   ' if ok else 'GUESS'} {question!r} -> {answer}")
    print(f"{honest}/{len(UNKNOWN)} honest")


if __name__ == "__main__":
    main()
