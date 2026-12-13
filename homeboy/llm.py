"""The brain: send the conversation to an LLM and get a reply back.

Works with a local model through Ollama, or an online one through OpenRouter.
Pick which one in config.py (LLM_PROVIDER).
"""
import re
from datetime import datetime

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from homeboy import config

ERROR_REPLY = "Sorry, I couldn't reach my brain just now. Try again in a sec."
EMPTY_REPLY = "Hmm, I've got nothing on that one."

# A sentence ends with . ! or ? followed by a space, or at a line break.
SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")


def create_llm() -> ChatOpenAI:
    """Connect to the LLM chosen in config.py.

    Ollama and OpenRouter both speak the same language as the OpenAI API,
    so ChatOpenAI works for both. Only the address and model change.
    """
    if config.LLM_PROVIDER == "ollama":
        return ChatOpenAI(
            base_url=config.OLLAMA_URL,
            api_key="ollama",  # Ollama doesn't check the key, but one must be given
            model=config.OLLAMA_MODEL,
            timeout=60,
            max_retries=1,
            # Tell Ollama to keep the model loaded, so the next answer starts fast.
            extra_body={"keep_alive": config.OLLAMA_KEEP_ALIVE},
        )

    if config.LLM_PROVIDER == "openrouter":
        if not config.OPENROUTER_API_KEY:
            raise RuntimeError("OPENROUTER_API_KEY is missing. Add it to the .env file.")
        return ChatOpenAI(
            base_url=config.OPENROUTER_URL,
            api_key=config.OPENROUTER_API_KEY,
            model=config.OPENROUTER_MODEL,
            timeout=30,
            max_retries=1,
        )

    raise ValueError(f"Unknown LLM_PROVIDER in config.py: {config.LLM_PROVIDER!r}")


llm = create_llm()


def build_messages(history: list[tuple[str, str]]) -> list:
    """Turn our conversation history into the message format the LLM expects.

    history is a list of (role, text) pairs, where role is "user" or "assistant".
    Example: [("user", "hi"), ("assistant", "Hey!"), ("user", "what's 2 + 2?")]
    """
    # Start with the instructions, including the current time.
    now = datetime.now().strftime("%A, %d %B %Y, %I:%M %p")
    messages = [SystemMessage(content=config.SYSTEM_PROMPT.format(now=now))]

    # Then add the most recent messages of the conversation.
    for role, text in history[-config.MAX_HISTORY:]:
        if role == "user":
            messages.append(HumanMessage(content=text))
        else:
            messages.append(AIMessage(content=text))
    return messages


def stream_reply(history: list[tuple[str, str]]):
    """Get the LLM's answer one sentence at a time, as soon as each is ready.

    The LLM sends its answer in small pieces (a few letters at a time).
    We collect the pieces, and every time a full sentence is complete we hand it
    out with `yield`. That way Homeboy can start talking before the LLM is done.

    Use it in a for loop:
        for sentence in stream_reply(history):
            speak(sentence)
    """
    text_so_far = ""  # pieces received that don't form a full sentence yet
    said_anything = False

    try:
        for piece in llm.stream(build_messages(history)):
            text_so_far += str(piece.content)

            # Hand out every complete sentence we have so far.
            while True:
                match = SENTENCE_END.search(text_so_far)
                if match is None:
                    break  # no complete sentence yet, wait for more pieces
                sentence = text_so_far[:match.start()].strip()
                text_so_far = text_so_far[match.end():]
                if sentence:
                    said_anything = True
                    yield sentence

    except Exception as error:
        # No internet, Ollama not running, server busy... say so instead of crashing.
        print(f"[llm] error: {error}")
        yield ERROR_REPLY
        return

    # Whatever is left at the end is the last sentence (it may have no full stop).
    last_sentence = text_so_far.strip()
    if last_sentence:
        said_anything = True
        yield last_sentence

    if not said_anything:
        yield EMPTY_REPLY


def get_reply(history: list[tuple[str, str]]) -> str:
    """Get the LLM's whole answer at once, as one piece of text."""
    return " ".join(stream_reply(history))


def warm_up() -> None:
    """Load the model now, so the first real question doesn't wait for it.

    Ollama needs a few seconds to load a model into memory the first time.
    Online models (OpenRouter) don't need this.
    """
    if config.LLM_PROVIDER != "ollama":
        return
    try:
        llm.invoke("hi")
    except Exception as error:
        print(f"[llm] warm up failed: {error}")


# Run this file on its own to test the LLM: it prints each sentence as it arrives.
if __name__ == "__main__":
    for sentence in stream_reply([("user", "Tell me a fun fact about space in three sentences.")]):
        print("->", sentence)
