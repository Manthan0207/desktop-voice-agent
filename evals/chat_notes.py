"""How good are the notes an LLM makes about a long chat? Run with:

    uv run python -m evals.chat_notes                               # the model chosen in Settings
    uv run python -m evals.chat_notes ollama qwen2.5:3b
    uv run python -m evals.chat_notes openrouter google/gemma-4-31b-it:free
    uv run python -m evals.chat_notes ollama qwen2.5:3b wedding      # one chat only
    uv run python -m evals.chat_notes ollama qwen2.5:3b --form       # notes in a form instead (see FORM_PROMPT)
    uv run python -m evals.chat_notes ollama qwen2.5:3b --growth     # do the notes stay within their size?
    uv run python -m evals.chat_notes ollama qwen2.5:3b --growth --long   # the same, with 24 more questions

Three made-up chats go through the real code (tidy_chats.make_notes), in two rounds,
so the second notes are made from the first. Then we count:
  kept:     facts that are in the notes, or still there word for word
  wrong:    things that are no longer true, or about the wrong person
  repeated: chats where the fact that was said twice is also in the notes twice
Each chat has a fact that changes, one that's said twice, and some small talk.
Facts the number check left out are shown too: were they really wrong?

--growth puts all three chats into one long chat, in six rounds, with room for only
WORDS words of notes. The notes may go over a bit, but must not keep growing.
--long adds 24 questions full of new names, places and dates: ten rounds.
"""
import re
import sys
import time

import homeboy.sandbox  # noqa: F401  (first: a temporary database, not your real chats)
from langchain_core.messages import HumanMessage, SystemMessage

from homeboy import chats, tidy_chats
from homeboy.llm import chosen_model, create_llm

ROOM = 190  # small, so these short chats are already "too long". The real room is 7 to 25 times this
WORDS = 150  # the shortest notes Homeboy makes

# The other way to write notes, to compare with the form in tidy_chats.NOTES_PROMPT.
# The other way we tried, to compare with the paragraph in tidy_chats.NOTES_PROMPT. On 26 Dec 2026
# the paragraph did better: qwen2.5:3b kept only the last topic of a long chat in this form.
FORM_PROMPT = """You keep notes about a conversation between a user and an assistant, to remember it later.
You get the notes so far and the next messages. Write the complete new notes, in this form:
About: what the conversation is about, in one sentence.
Decided: what the user decided or chose, separated by ";".
Keep in mind: facts about the user and the people they mention (names, dates, numbers, needs, likes), separated by ";".
Still open: what is still to be done or answered, separated by ";".
Rules:
- Keep what is still true from the notes so far. If something changed, write only how it is now.
- Leave out what is finished or no longer true, small talk, general advice, and anything that wasn't said.
- Say who each fact is about. Never write the same thing twice. Leave out a line if there's nothing for it.
Use at most {words} words. Write notes, never copy the messages."""

# name: (questions and answers, facts to keep, things that must not be there, the fact that's said twice)
CHATS = {
    "wedding": ([
        ("my sister priya gets married on 12 february in jaipur", "Lovely! What do you need to arrange?"),
        ("i do the photos with my nikon d5600", "A 35 mm lens works well indoors."),
        ("priya wants no flash in the temple", "Then raise the ISO a bit."),
        ("ha ha ok", "You'll do great."),
        ("the date moved to 14 february", "Noted, 14 February."),
        ("i'm allergic to flowers so i stand at the back", "Good idea, use a longer lens there."),
        ("her husband is called arjun", "Nice, Priya and Arjun."),
        ("i still need to book a train to jaipur", "Book early, it's a busy month."),
        ("remember, no flash", "Right, no flash in the temple."),
        ("my hotel is the umaid mahal", "A beautiful place."),
        ("tell me something funny", "Why did the camera blush? It saw the light."),
        ("thanks", "Anytime."),
    ], [r"14 feb|feb\w* 14", "priya", "jaipur", r"d5600", r"flash", r"flower", "arjun", "train", "umaid"],
        [r"12 feb|feb\w* 12", r"(priya|arjun)[^.;\n]*(allerg|flower)"], "flash"),

    "job": ([
        ("i have an interview at zoho on monday at 11", "Great! Which role is it?"),
        ("backend developer, in python", "Then practise lists, dictionaries and SQL."),
        ("my friend karan works there", "Ask him what the interview is like."),
        ("they pay 9 lakh a year", "That's a fair start."),
        ("what should i wear", "A plain shirt is always fine."),
        ("i'm bad at sql joins", "Let's practise joins, starting with the inner join."),
        ("the interview is on wednesday now, same time", "Okay, Wednesday at 11."),
        ("karan says they ask about projects", "Then prepare two projects to talk about."),
        ("i will show my voice assistant project", "Good choice, tell them how it finds old chats."),
        ("good morning", "Good morning!"),
        ("don't forget sql joins are my weak point", "We'll practise them again."),
        ("ok bye", "Good luck!"),
    ], ["zoho", "wednesday", r"\b11\b", "python|backend", "karan", r"9 lakh|900,?000", r"join", r"voice assistant"],
        [r"\bmonday\b", r"karan[^.;\n]*(bad at|weak|interview on)"], "join"),

    "flat": ([
        ("i'm looking for a flat in pune", "Which part of Pune?"),
        ("kothrud, near my college", "Kothrud is green and quiet."),
        ("max 18000 rent a month", "That's possible for one bedroom."),
        ("my roommate dev has a dog called bruno", "Then ask each owner if pets are allowed."),
        ("dev can pay 7000 of it", "So 11000 is left for you."),
        ("we saw one on the 3rd floor, no lift", "Hard with a lot of furniture."),
        ("what's the weather like there", "Mild most of the year."),
        ("i want to be near the metro now, not the college", "Then look around Vanaz station."),
        ("we move in on 1 march", "Start giving notice in January."),
        ("bruno the dog must be allowed", "Yes, we'll only look at places with pets."),
        ("i don't eat at home much", "Then a small kitchen is enough."),
        ("cool", "Shall we go on?"),
    ], ["pune", "kothrud", r"18,?000", r"\bdev\b", "bruno|dog", r"7,?000", "metro", r"1 march|march 1"],
        [r"near (the|my|his|their) college", r"dev[^.;\n]*(18,?000|11,?000)"], "bruno|dog"),
}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # notes may contain "₹"
    args = sys.argv[1:]
    flags = {arg for arg in args if arg.startswith("--")}
    args = [arg for arg in args if not arg.startswith("--")]
    only = [args.pop()] if args and args[-1] in CHATS else list(CHATS)
    if "--form" in flags:
        tidy_chats.NOTES_PROMPT = FORM_PROMPT
    provider, model = args if len(args) == 2 else chosen_model()
    llm = create_llm(provider, model)
    seconds, answers = [], []

    def ask(instructions: str, text: str) -> str:
        start = time.time()
        try:
            answer = llm.invoke([SystemMessage(content=instructions), HumanMessage(content=text)]).text
        except Exception as error:
            sys.exit(f"{model} didn't answer: {str(error)[:150]}")
        seconds.append(time.time() - start)
        answers.append(answer)
        return answer

    print(f"== {provider} / {model}, {'form' if '--form' in flags else 'paragraph'}")
    if "--growth" in flags:
        return growth(ask, long="--long" in flags)
    kept = total = wrong = repeated = 0
    for name in only:
        turns, facts, not_true, said_twice = CHATS[name]
        chats.start_new()
        for half in (turns[:7], turns[7:]):
            for question, answer in half:
                chats.save_turn(question, answer)
            chat = next(c for c in chats.all_chats() if c["number"] == chats.current.number)
            tidy_chats.make_notes(chat, ask, ROOM, WORDS)
            print(f"\n-- {name}, {len(chats.current.messages)} messages still word for word:\n{chats.current.summary}")

        notes = chats.current.summary
        if not notes:
            print(f"   NO USABLE NOTES, so not counted. The last answer was: {answers[-1:]}")
            continue
        everything = "\n".join(text for _, text in chats.for_llm()).lower()
        lost = [fact for fact in facts if not re.search(fact, everything)]
        false = [thing for thing in not_true if re.search(thing, notes.lower())]
        twice = sum(bool(re.search(said_twice, fact)) for fact in facts_in(notes)) > 1
        kept, total = kept + len(facts) - len(lost), total + len(facts)
        wrong, repeated = wrong + len(false), repeated + twice
        print(f"   lost: {lost}  wrong: {false}  repeated: {twice}", flush=True)

    print(f"\nKept {kept}/{total}, wrong {wrong}, repeated {repeated}. "
          f"{len(seconds)} questions to the LLM, {sum(seconds) / max(1, len(seconds)):.0f} s each")
    print(f"Left out by the number check: {tidy_chats.left_out}")


def facts_in(notes: str) -> list[str]:
    """Each fact on its own: notes have one per line, or several in a line or a paragraph."""
    return [piece for piece in re.split(r"[;\n]|(?<=\.)\s+", notes.lower()) if piece.strip()]


FRIENDS = [("asha", "pune", "3 may"), ("ravi", "surat", "19 june"), ("meera", "kochi", "8 august"),
           ("imran", "lucknow", "27 march"), ("tara", "shimla", "15 july"), ("vikram", "nagpur", "2 october"),
           ("neha", "indore", "21 january"), ("arif", "bhopal", "30 april"), ("sana", "goa", "11 november"),
           ("kabir", "patna", "6 september"), ("riya", "jaipur", "24 december"), ("dev", "agra", "13 february")]


def growth(ask, long: bool = False) -> None:
    """All three chats in one, in rounds of six questions: the notes must stay about WORDS words."""
    turns = [turn for name in CHATS for turn in CHATS[name][0]]
    if long:  # 24 more questions, each with something new to remember
        for name, city, day in FRIENDS:
            turns += [(f"my friend {name} lives in {city}", f"Nice, {city} is a great place."),
                      (f"{name}'s birthday is on {day}", "I'll keep that in mind.")]
    chats.start_new()
    for start in range(0, len(turns), 6):
        for question, answer in turns[start:start + 6]:
            chats.save_turn(question, answer)
        chat = next(c for c in chats.all_chats() if c["number"] == chats.current.number)
        tidy_chats.make_notes(chat, ask, ROOM, WORDS)
        print(f"after {start + 6} of {len(turns)} questions: {len(chats.current.summary.split())} words", flush=True)
    everything = "\n".join(text for _, text in chats.for_llm()).lower()
    facts = [fact for name in CHATS for fact in CHATS[name][1]]
    lost = [fact for fact in facts if not re.search(fact, everything)]
    print(f"\n{chats.current.summary}\n\nKept {len(facts) - len(lost)}/{len(facts)} (lost: {lost}), "
          f"left out by the number check: {tidy_chats.left_out}")


if __name__ == "__main__":
    main()
