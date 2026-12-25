"""Web search with DuckDuckGo: free, no key needed.

We fetch the top results and hand them to the LLM, which sums them up.
The LLM has no tools while it does that, so text on a web page can't make
Homeboy do anything.
"""
from ddgs import DDGS

from homeboy.tools.base import Result, log

HOW_MANY = 4  # results to read

# ddgs can ask several search engines. Any one of them sometimes returns nothing,
# so we try them in this order until one works.
ENGINES = ["auto", "google", "yahoo"]


def _results(query: str) -> list[dict]:
    for engine in ENGINES:
        try:
            results = DDGS().text(query, max_results=HOW_MANY, backend=engine)
            if results:
                return results
        except Exception as error:  # ddgs raises its own error types; any failure means "try the next"
            log.warning("web search with %s failed: %s", engine, type(error).__name__)
    return []


def search(query: str) -> Result:
    """Search the web and return the top results as facts for the LLM."""
    results = _results(query)
    if not results:
        return Result(say="Sorry, the web search didn't find anything just now.")

    lines = [f"Web search results for: {query}"]
    for result in results:
        lines.append(f"- {result['title']}: {result['body']}")
    return Result(facts="\n".join(lines))
