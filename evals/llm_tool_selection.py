"""How well does the LLM pick tools, when no rule matched? Run with:

    uv run python -m evals.llm_tool_selection                      # the model chosen in Settings
    uv run python -m evals.llm_tool_selection ollama qwen2.5:3b
    uv run python -m evals.llm_tool_selection ollama qwen2.5:3b --chat
    uv run python -m evals.llm_tool_selection openrouter z-ai/glm-5.3:free --sample

Uses the same phrases as evals/tool_selection.py (the rules' test set), and the
same tools (LLM_TOOLS) and instructions Homeboy really uses. Nothing is opened
or changed: we only look at what the LLM picked.

Two numbers matter:
  - Wanted a tool: did it pick the right one?
  - Just chatting: how often did it pick a tool anyway? Each of those is a
    pointless "Want me to...?" question. Too many, and you stop listening.
Memory phrases count as "no tool": the LLM isn't given memory tools.

--sample: only 20 of the phrases, for free online models with a daily limit.
--chat:   only the "just chatting" phrases.
"""
import sys
import time

from evals.tool_cases import CASES, FRESH, MEMORY_CASES, MEMORY_FRESH, SECOND_ROUND
from homeboy import config
from homeboy.llm import build_messages, create_llm
from homeboy.tools import LLM_TOOLS


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    provider = args[0] if len(args) > 0 else config.LLM_PROVIDER
    model = args[1] if len(args) > 1 else config.LLM_MODEL
    cases = CASES + SECOND_ROUND + MEMORY_CASES + FRESH + MEMORY_FRESH
    if "--sample" in sys.argv:
        cases = (FRESH + MEMORY_FRESH)[::3]  # every third fresh phrase: 20
    if "--chat" in sys.argv:
        cases = [case for case in cases if case[1] is None or case[1].startswith("memory")]
    wait = 4 if provider == "openrouter" else 0  # free models allow about 20 a minute

    llm = create_llm(provider, model).bind_tools(LLM_TOOLS)
    print(f"== {provider} / {model}, {len(cases)} phrases")
    tool_right = tool_total = chat_asked = chat_total = 0
    seconds = []
    for said, want_tool, want_details in cases:
        if want_tool and want_tool.startswith("memory"):
            want_tool = None  # memory is the rules' job

        start = time.time()
        try:
            reply = llm.invoke(build_messages([("user", said)], tools=True))
        except Exception as error:
            print(f"ERROR  {said!r}: {str(error)[:120]}")
            continue
        seconds.append(time.time() - start)
        call = reply.tool_calls[0] if reply.tool_calls else None
        got_tool = call["name"] if call else None

        if want_tool is None:
            chat_total += 1
            if got_tool:
                chat_asked += 1
                print(f"ASKS   {said!r}: would ask about {got_tool} {call['args']}")
        else:
            tool_total += 1
            # Search and YouTube wording can differ a little ("the best laptops" or
            # "best laptops") and still work, so only other details must match exactly.
            details_ok = call is not None and all(
                str(call["args"].get(k, "")).lower() == str(v).lower()
                for k, v in want_details.items() if k != "query")
            if got_tool == want_tool and details_ok:
                tool_right += 1
            else:
                print(f"WRONG  {said!r}: picked {got_tool} {call['args'] if call else ''}, "
                      f"should be {want_tool} {want_details}")
        time.sleep(wait)

    print(f"\nWanted a tool, picked the right one:  {tool_right}/{tool_total}")
    print(f"Just chatting, but it picked a tool:  {chat_asked}/{chat_total}")
    if seconds:
        print(f"Time per phrase: {sum(seconds) / len(seconds):.1f} s on average, slowest {max(seconds):.1f} s")


if __name__ == "__main__":
    main()
