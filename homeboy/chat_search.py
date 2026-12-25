"""Finds old chats by words AND by meaning together ("hybrid search").

  By words:   "wake word" finds the chats that contain those words. Best for names.
  By meaning: "that holiday thing" finds the Goa trip, though it shares no word with it.
              A small model (embeddinggemma, in Ollama) turns text into 768 numbers.
              Texts that mean about the same get about the same numbers, and Postgres
              (with pgvector) finds the nearest ones quickly.

A search by meaning always finds *something*, even when nothing fits. So there are three
outcomes: sure (open it), unsure (ask), and nothing fits (then closest() gives the nearest
ones, to ask about). evals/chat_search.py checks them.

The texts never leave this PC, also when you use an online LLM. Without the model
(or without Ollama), the search goes on by words only.
"""
import logging
import re

import numpy as np
import requests

from homeboy import storage

log = logging.getLogger("homeboy")

MODEL = "embeddinggemma"  # get it with: ollama pull embeddinggemma
# How this model wants its texts. Another model needs other texts, and other limits below.
QUESTION = "task: search result | query: {}"
DOCUMENT = "title: {title} | text: {question} {answer}"

# A chat's score is how alike the meaning is (chats that have nothing to do with the
# question mostly get less than 0.2), plus this much if it contains all the words.
WORDS_COUNT = 0.15
SURE = 0.30    # from here on, it's really about that
MAYBE = 0.25   # below this, it doesn't fit. In between: ask
AS_GOOD = 0.03  # chats this close to the best one fit just as well

NOT_LEARNED_YET = 0.2  # a new chat, before Homeboy slept: its words have to do it


def best(about: str, among: list[int]) -> tuple[list[int], bool]:
    """The chats that fit, the best first, and whether we're sure.

    One and sure: that's the one. Several, or not sure: ask. None: nothing fits.
    among: the numbers of the chats to look in.
    """
    scores = _scores(about, among)
    top = max(scores.values(), default=0)
    fitting = [number for number in among if scores[number] >= max(MAYBE, top - AS_GOOD)]
    return sorted(fitting, key=scores.get, reverse=True), top >= SURE


def closest(about: str, among: list[int], how_many: int = 3) -> list[int]:
    """The nearest chats, also when none really fits."""
    return sorted(among, key=_scores(about, among).get, reverse=True)[:how_many]


def _scores(about: str, among: list[int]) -> dict[int, float]:
    """How well each chat fits, by words and meaning together."""
    words = _with_words(about, among)
    alike = _by_meaning(about, among)
    if alike is None:  # no model: only the words count
        most = max(words.values(), default=0)
        return {number: SURE if most and words.get(number, 0) == most else 0 for number in among}
    return {number: alike.get(number, 0) + WORDS_COUNT * words.get(number, 0) for number in among}


def best_messages(about: str, chat: int, before: int = 2**62, least: float = 0.0) -> list[int]:
    """The three questions in this chat that fit best (each with its answer).

    before: only messages older than this one.
    least:  how alike in meaning they must be at least (0 to 1). Below that, only the words count.
    """
    numbers = _numbers_for([QUESTION.format(about)])
    rows = []
    with storage.database() as db:
        if numbers is not None:
            rows = db.execute("""SELECT number FROM messages WHERE chat = %s AND number < %s AND meaning IS NOT NULL
                                 AND 1 - (meaning <=> %s) >= %s ORDER BY meaning <=> %s LIMIT 3""",
                              (chat, before, numbers[0], least, numbers[0])).fetchall()
        if not rows:  # no model, or too new: Homeboy learns the meaning while it sleeps
            rows = db.execute("""SELECT number FROM messages WHERE chat = %s AND number < %s
                                 AND words @@ plainto_tsquery('english', %s) ORDER BY number DESC LIMIT 3""",
                              (chat, before, about)).fetchall()
    return [row["number"] for row in rows]


def _with_words(about: str, among: list[int]) -> dict[int, float]:
    """For each chat, which part of the words it contains (0 to 1), in its messages or title."""
    words = sorted(set(re.findall(r"\w+", about.lower())))
    with storage.database() as db:
        rows = db.execute("""
            SELECT found.chat, count(DISTINCT asked.word) AS words
            FROM unnest(%s::text[]) AS asked (word)
            JOIN (SELECT chat, words FROM messages WHERE tool <> 'chat_find'  -- "find our Goa chat" isn't about Goa
                  UNION ALL
                  SELECT number, to_tsvector('english', title) FROM chats) AS found
              ON found.words @@ plainto_tsquery('english', asked.word)
            WHERE found.chat = ANY(%s)
            GROUP BY found.chat""", (words, among)).fetchall()
    return {row["chat"]: row["words"] / len(words) for row in rows}


def _by_meaning(about: str, among: list[int]) -> dict[int, float] | None:
    """For the nearest chats, how alike their best part is (0 to 1). None if the model isn't there."""
    numbers = _numbers_for([QUESTION.format(about)])
    if numbers is None:
        return None
    with storage.database() as db:
        rows = db.execute("""
            SELECT chat, max(1 - distance) AS alike
            FROM (SELECT chat, meaning <=> %s AS distance FROM messages
                  WHERE meaning IS NOT NULL ORDER BY distance LIMIT 40) AS nearest
            WHERE chat = ANY(%s) GROUP BY chat""", (numbers[0], among)).fetchall()
        new = db.execute("""SELECT chat FROM messages WHERE chat = ANY(%s)
                            GROUP BY chat HAVING count(meaning) = 0""", (among,)).fetchall()
    return {row["chat"]: NOT_LEARNED_YET for row in new} | {row["chat"]: row["alike"] for row in rows}


def learn_new_messages() -> None:
    """Work out the meaning of questions and answers that don't have one yet, 20 at a time.

    Called while Homeboy sleeps. The chat's title goes in too: it often says what "it" is.
    """
    # The numbers of two models can't be compared: after a change of model, start again.
    if storage.get_setting("meaning_model") != MODEL:
        with storage.database() as db:
            db.execute("UPDATE messages SET meaning = NULL")
        storage.save_setting("meaning_model", MODEL)

    while True:
        with storage.database() as db:
            rows = db.execute("""
                SELECT question.number, chats.title, question.text AS question, answer.text AS answer
                FROM messages AS question
                JOIN chats ON chats.number = question.chat
                LEFT JOIN LATERAL (SELECT text FROM messages WHERE chat = question.chat
                                   AND number > question.number ORDER BY number LIMIT 1) AS answer ON true
                WHERE question.role = 'user' AND question.meaning IS NULL AND question.tool = ANY(%s)
                ORDER BY question.number DESC LIMIT 20""", (["", "search", "weather"],)).fetchall()
        if not rows:
            return
        texts = [DOCUMENT.format(title=row["title"] or "none", question=row["question"],
                                 answer=row["answer"] or "")[:2000] for row in rows]
        numbers = _numbers_for(texts)
        if numbers is None:
            return  # no model: the search by words still works
        with storage.database() as db:
            for row, meaning in zip(rows, numbers):
                db.execute("UPDATE messages SET meaning = %s WHERE number = %s", (meaning, row["number"]))


def _numbers_for(texts: list[str]) -> list[np.ndarray] | None:
    """Turn texts into the numbers that stand for their meaning. None if that isn't possible."""
    try:
        # keep_alive: free its memory (about 700 MB) again after a minute.
        reply = requests.post("http://127.0.0.1:11434/api/embed", timeout=30,
                              json={"model": MODEL, "input": texts, "keep_alive": "1m"})
        reply.raise_for_status()
        return [np.array(numbers, dtype=np.float32) for numbers in reply.json()["embeddings"]]
    except requests.RequestException as error:
        log.info("no search by meaning (%s): is %s in Ollama?", type(error).__name__, MODEL)
        return None
