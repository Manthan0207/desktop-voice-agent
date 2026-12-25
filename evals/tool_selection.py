"""Check that the router picks the right tool. Run with:

    uv run python -m evals.tool_selection

It prints every mistake and the score. A phrase that should use no tool but makes
Homeboy ask "should I...?" first counts as right, since you can say no. Nothing is opened or changed on the PC:
the router only decides, it doesn't run the tools.
Add a case to evals/tool_cases.py whenever Homeboy misunderstands you.
"""
from evals.tool_cases import (CASES, CHAT_CASES, CHAT_FRESH, FRESH, MEMORY_CASES, MEMORY_FRESH,
                              SAID_BEFORE_CASES, SAID_BEFORE_FRESH, SECOND_ROUND)
from homeboy import router
from homeboy.tools import apps


def check(said: str, want_tool: str | None, want_details: dict) -> str | None:
    """Returns what went wrong, or None if the router got it right."""
    command = router.understand(said)
    if want_tool is None and command is not None and command.unsure:
        return None  # it asks "should I...?" first, and you can say no: that's safe
    got_tool = command.tool if command else None
    if got_tool != want_tool:
        return f"picked {got_tool}, should be {want_tool}"
    for key, value in want_details.items():
        if command.details.get(key) != value:
            return f"{key} = {command.details.get(key)!r}, should be {value!r}"
    return None


def main() -> None:
    apps.load_app_list()  # "start X" needs to know which apps exist

    rounds = (
        ("Cases the rules were built from", CASES + SECOND_ROUND + MEMORY_CASES + CHAT_CASES + SAID_BEFORE_CASES),
        ("Fresh phrasings (never tuned to: the honest score)", FRESH + MEMORY_FRESH + CHAT_FRESH + SAID_BEFORE_FRESH),
    )
    for title, cases in rounds:
        print(f"== {title}")
        mistakes = 0
        for said, want_tool, want_details in cases:
            problem = check(said, want_tool, want_details)
            if problem:
                mistakes += 1
                print(f"WRONG  {said!r}: {problem}")
        no_tool = sum(1 for case in cases if case[1] is None)
        print(f"{len(cases) - mistakes}/{len(cases)} right "
              f"({len(cases) - no_tool} should use a tool, {no_tool} should not)\n")

if __name__ == "__main__":
    main()
