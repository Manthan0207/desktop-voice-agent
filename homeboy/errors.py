"""Turns a technical LLM error into one clear sentence: what's wrong, and what to do.

"Error code: 402 - {'error': {'message': 'This request requires more credits..."
becomes "Your OpenRouter account is out of credit. Add some, or pick another model
on the Settings page."

Online providers answer with a status number. They mostly mean the same thing
everywhere, but not always, so for some we also look at the words in the error.
"""
from homeboy import config

SETTINGS = "on the Settings page"


def status_of(error: Exception) -> int | None:
    """The status number in an error (like 429), or None if it has none."""
    status = getattr(error, "status_code", None)
    if status is None:  # errors from `requests` keep it inside the response
        status = getattr(getattr(error, "response", None), "status_code", None)
    if status is None:  # an error halfway through an answer keeps it in the body
        body = getattr(error, "body", None)
        status = body.get("code") if isinstance(body, dict) else None
    return status if isinstance(status, int) else None


def explain(error: Exception, provider: str, model: str) -> str:
    """One sentence or two for the user. Also good to say out loud."""
    if isinstance(error, RuntimeError):
        return str(error)  # our own message, already clear (like "Your Groq key is missing")

    status = status_of(error)
    words = f"{error} {getattr(error, 'body', '')}".lower()
    model = model or "that model"
    if provider == "ollama":
        return _explain_ollama(status, words, model)

    name = config.provider_name(provider)

    # Out of money. OpenAI says 429 for it (like "too many questions"), Anthropic says 400.
    if status == 402 or "insufficient_quota" in words or "credit balance" in words:
        return f"Your {name} account is out of credit. Add some, or pick another model {SETTINGS}."
    # Anthropic can also stop halfway through an answer. The status then still says 200 ("fine").
    if status == 429 or "rate_limit_error" in words:
        if "per day" in words or "per-day" in words:
            return f"You've reached today's limit for {name}. Try again tomorrow, or pick another model {SETTINGS}."
        return f"{name} says that's too many questions for now. Wait a minute and try again."
    if status == 401:
        return f"{name} didn't accept your key. Check it {SETTINGS}."
    if status == 403:
        return f"Your {name} key isn't allowed to use {model}. Pick another model {SETTINGS}."
    # An unknown model: usually 404, but OpenRouter says 400, and so does Groq for one it retired.
    if status == 404 or "not a valid model" in words or "decommissioned" in words:
        return f"{name} doesn't have the model {model} any more. Pick another one {SETTINGS}."
    if status == 413 or "context length" in words or "too long" in words:
        return f"That was too much text for {model}. Try a shorter question, or restart me to start a fresh chat."
    if (status is not None and status >= 500) or "overloaded" in words:
        return f"{name} is having problems right now. Try again in a minute."
    if _timed_out(error):
        return f"{name} is taking too long to answer. Try again in a minute."
    if _cant_connect(error):
        return f"I can't reach {name}. Is the internet working?"
    return f"Something went wrong with {name}. The details are in my log."


def _explain_ollama(status: int | None, words: str, model: str) -> str:
    """Problems with a model on this PC."""
    if status == 404:
        return f"The model {model} isn't downloaded. Pick another one {SETTINGS}, or run: ollama pull {model}"
    if "memory" in words:
        return f"There isn't enough free memory for {model}. Close some apps, or pick a smaller model {SETTINGS}."
    if "timed out" in words or "timeout" in words:
        return f"{model} is taking too long to answer. Your PC may be busy, or the model may be too big for it."
    if status is None:
        return "I can't reach Ollama, my brain on this PC. Start Ollama and try again."
    return "Ollama had a problem. Restarting Ollama may help. The details are in my log."


def cant_use_tools(error: Exception) -> bool:
    """Some models can only chat: they refuse a question that comes with tools."""
    words = str(error).lower()
    return "support tool" in words or "tool use" in words


def _timed_out(error: Exception) -> bool:
    return "timeout" in type(error).__name__.lower() or "timed out" in str(error).lower()


def _cant_connect(error: Exception) -> bool:
    return "connect" in type(error).__name__.lower() or isinstance(error, ConnectionError)
