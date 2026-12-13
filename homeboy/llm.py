"""The brain: send the conversation to an LLM and get a reply back.

Uses a free model through OpenRouter (https://openrouter.ai).
"""
from datetime import datetime

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from homeboy import config

if not config.OPENROUTER_API_KEY:
    raise RuntimeError("OPENROUTER_API_KEY is missing. Add it to the .env file.")

# OpenRouter speaks the same language as the OpenAI API, so we use ChatOpenAI.
llm = ChatOpenAI(
    base_url=config.LLM_BASE_URL,
    api_key=config.OPENROUTER_API_KEY,
    model=config.LLM_MODEL,
    timeout=30,    # seconds to wait for an answer
    max_retries=1,
)


def get_reply(history: list[tuple[str, str]]) -> str:
    """Get the LLM's answer to the conversation so far.

    history is a list of (role, text) pairs, where role is "user" or "assistant".
    Example: [("user", "hi"), ("assistant", "Hey!"), ("user", "what's 2 + 2?")]
    """
    # 1. Start with the instructions, including the current time.
    now = datetime.now().strftime("%A, %d %B %Y, %I:%M %p")
    messages = [SystemMessage(content=config.SYSTEM_PROMPT.format(now=now))]

    # 2. Add the most recent messages of the conversation.
    for role, text in history[-config.MAX_HISTORY:]:
        if role == "user":
            messages.append(HumanMessage(content=text))
        else:
            messages.append(AIMessage(content=text))

    # 3. Ask the LLM. If it fails (no internet, server busy), say so instead of crashing.
    try:
        response = llm.invoke(messages)
    except Exception as error:
        print(f"[llm] error: {error}")
        return "Sorry, I couldn't reach my brain just now. Try again in a sec."

    reply = str(response.content).strip()
    return reply or "Hmm, I've got nothing on that one."


# Run this file on its own to test the LLM.
if __name__ == "__main__":
    print(get_reply([("user", "hi")]))
