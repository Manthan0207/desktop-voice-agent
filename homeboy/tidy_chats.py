"""Housekeeping for chats, done while Homeboy sleeps: titles, summaries, and learning
what new messages mean (for the search).

It uses the LLM, which is slow on a small PC, so it never runs during a conversation,
and it stops the moment you wake Homeboy up (then it tries again next time).
"""
import threading

from homeboy import chat_search, chats, config

KEEP_WORD_FOR_WORD = 10  # the newest messages the LLM still gets exactly as they were said

TITLE_PROMPT = """Give this conversation a title of two to five words. Name the thing the user
is working on or asking about, so they recognize it later. Like: Goa trip plan, Python homework help.
Answer with only the title.

{text}"""

SUMMARY_PROMPT = """Summarize this conversation between a user and an assistant in at most 120 words.
Keep every name, number, date, decision and open question. Leave out small talk.
Only write what was really said. Write plain sentences.

{text}"""

_busy = threading.Lock()  # only one at a time


def tidy_up(ask) -> None:
    """Make the titles and summaries that are still missing.

    ask: a function that sends a prompt to the LLM and returns the answer,
         or None if it was stopped (see llm.ask_while_asleep).
    """
    if not chats.is_on() or not _busy.acquire(blocking=False):
        return
    try:
        for chat in chats.without_title()[:3]:
            text = as_text(chats.messages_of(chat["number"])[:8])
            title = ask(TITLE_PROMPT.format(text=text))
            if title is None:
                return
            chats.set_title(chat["number"], clean_title(title) or "Chat")
        chat_search.learn_new_messages()  # so they can be found by meaning
        for chat in chats.all_chats()[:3]:
            if not summarize(chat, ask):
                return
    finally:
        _busy.release()


def summarize(chat: dict, ask) -> bool:
    """Summarize the older messages, if there are too many. The messages themselves stay.

    Returns False if it was stopped.
    """
    new = [m for m in chats.messages_of(chat["number"]) if m["number"] > chat["summarized_up_to"]]
    if len(new) <= config.MAX_HISTORY:
        return True  # it still fits
    older = new[:-KEEP_WORD_FOR_WORD]
    text = as_text(older)
    if chat["summary"]:
        text = f"(What happened before: {chat['summary']})\n{text}"
    summary = ask(SUMMARY_PROMPT.format(text=text))
    if summary:
        chats.set_summary(chat["number"], summary, up_to=older[-1]["number"])
    return summary is not None


def as_text(messages: list[dict]) -> str:
    return "\n".join(f"{'User' if m['role'] == 'user' else 'Assistant'}: {m['text']}" for m in messages)


def clean_title(title: str) -> str:
    """ 'Title: "Planning a Goa Trip."' -> 'Planning a Goa Trip' """
    title = title.strip().splitlines()[0] if title.strip() else ""
    return title.removeprefix("Title:").strip(" \"'*.")[:60]
