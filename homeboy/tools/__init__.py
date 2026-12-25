"""Homeboy's tools: things it can do on your PC or look up online.

Who decides which tool to use:
  1. The router (router.py): simple rules, instant and certain.
  2. If no rule matches, the LLM may pick one of LLM_TOOLS (below). The 3B model
     is often wrong (see evals/llm_tool_selection.py), so Homeboy asks you first.

TOOLS lists every tool, with two notes about each one:

  ask_first: a mistake would be hard to undo, so Homeboy always asks "should I
             go ahead?" and only does it if you clearly say yes, whoever picked
             it. (Anything like closing apps, sending messages or shutting down must.)
  looks_up:  it fetches information online, so Homeboy says "One sec." first,
             and the LLM turns the facts into the answer.
"""
from dataclasses import dataclass
from typing import Callable, Literal

from langchain_core.tools import tool

from homeboy.tools import apps, memory, old_chats, pc, reminders, search, weather
from homeboy.tools.base import Result


@dataclass
class Tool:
    run: Callable[..., Result]
    description: str         # what it does, for the "should I go ahead?" question
    ask_first: bool = False
    looks_up: bool = False
    harmless: bool = False   # only looks at your own things: the LLM may use it without asking


TOOLS = {
    "open":            Tool(apps.open_thing, "open {name}"),
    "youtube":         Tool(apps.play_on_youtube, "play {query} on YouTube"),
    "media":           Tool(pc.media, "press the {button} key"),
    "volume_change":   Tool(pc.change_volume, "turn the volume {direction}"),
    "volume_set":      Tool(pc.set_volume, "set the volume to {percent}"),
    "mute":            Tool(pc.mute, "turn mute {on}"),
    "battery":         Tool(pc.battery, "check the battery"),
    "time":            Tool(pc.time_now, "tell the time"),
    "date":            Tool(pc.date_today, "tell the date"),
    "reminder_set":    Tool(reminders.set_reminder, "set this: {text}"),
    "reminder_list":   Tool(reminders.list_reminders, "list your reminders"),
    "reminder_cancel": Tool(reminders.cancel_reminders, "cancel your {kind}s"),
    "memory_save":     Tool(memory.save_memory, "remember that"),
    "memory_list":     Tool(memory.list_memories, "tell you what I remember"),
    "memory_forget":   Tool(memory.forget_memory, "forget that"),
    "memory_forget_all": Tool(memory.forget_everything, "forget everything I remember about you",
                              ask_first=True),
    "chat_new":        Tool(old_chats.new_chat, "start a new chat"),
    "chat_find":       Tool(old_chats.find_chat, "look for {about} in our old chats", harmless=True),
    "weather":         Tool(weather.weather, "check the weather", looks_up=True),
    "search":          Tool(search.search, "search the web for {query}", looks_up=True),
}


def must_ask_first(name: str, details: dict) -> bool:
    """Is this too hard to undo to do without asking? ("cancel all reminders" is, one timer isn't.)"""
    if name == "reminder_cancel":
        # Not given means "all": cancel_reminders' own default. (The LLM sometimes leaves it out.)
        return details.get("every", True)
    return TOOLS[name].ask_first


# ----- The tools the LLM may pick -----
# Written with LangChain's @tool: the LLM sees each one's name, the first line
# of its description, and what each input means (from "Args:").
# Memory tools are left out on purpose: memories come only from what YOU say
# after "remember" (router.py), and in our test the 3B model "remembered" jokes
# and stories it made up itself.
# They're never run by LangChain: Homeboy runs them (after asking you, if needed).

@tool("open", parse_docstring=True)
def open_for_llm(name: str):
    """Open an app or a website on the PC.

    Args:
        name: the app or website, e.g. spotify, youtube, github.com
    """
    return apps.open_thing(name)


@tool("youtube", parse_docstring=True)
def youtube_for_llm(query: str):
    """Play a video or music on YouTube.

    Args:
        query: what to play
    """
    return apps.play_on_youtube(query)


@tool("media", parse_docstring=True)
def media_for_llm(button: Literal["play_pause", "stop", "next", "previous"]):
    """Press a media key to control music or video that's playing.

    Args:
        button: which key
    """
    return pc.media(button)


@tool("volume_change", parse_docstring=True)
def volume_change_for_llm(direction: Literal["up", "down"]):
    """Turn the PC's volume up or down a step.

    Args:
        direction: up or down
    """
    return pc.change_volume(direction)


@tool("volume_set", parse_docstring=True)
def volume_set_for_llm(percent: int):
    """Set the PC's volume to a percentage.

    Args:
        percent: 0 to 100
    """
    return pc.set_volume(percent)


@tool("mute", parse_docstring=True)
def mute_for_llm(on: bool):
    """Mute or unmute the PC.

    Args:
        on: true to mute, false to unmute
    """
    return pc.mute(on)


@tool("battery")
def battery_for_llm():
    """Tell the PC's battery level."""
    return pc.battery()


@tool("time")
def time_for_llm():
    """Tell the current time."""
    return pc.time_now()


@tool("date")
def date_for_llm():
    """Tell today's date."""
    return pc.date_today()


@tool("reminder_set", parse_docstring=True)
def reminder_set_for_llm(text: str):
    """Set a timer, reminder or alarm.

    Args:
        text: the user's words, e.g. remind me in 10 minutes to call mom
    """
    return reminders.set_reminder(text)


@tool("reminder_list")
def reminder_list_for_llm():
    """List the timers, reminders and alarms that are set."""
    return reminders.list_reminders()


@tool("reminder_cancel", parse_docstring=True)
def reminder_cancel_for_llm(kind: Literal["timer", "reminder", "alarm"], every: bool):
    """Cancel timers, reminders or alarms.

    Args:
        kind: timer, reminder or alarm
        every: true to cancel all of that kind, false for only the newest one
    """
    return reminders.cancel_reminders(kind, every)


@tool("weather", parse_docstring=True)
def weather_for_llm(city: str = ""):
    """Get the weather forecast.

    Args:
        city: the city, or empty for the user's home city
    """
    return weather.weather(city)


@tool("search", parse_docstring=True)
def search_for_llm(query: str):
    """Search the web for fresh information: news, sports scores, prices, recent events.

    Args:
        query: what to search for
    """
    return search.search(query)


@tool("chat_find", parse_docstring=True)
def chat_find_for_llm(about: str):
    """Look up something the user and you said before that you can't see now: earlier in this chat, or in an older one.

    Args:
        about: what to look for, in a few words
    """
    return old_chats.find_chat(about, when="earlier")  # this chat first, then the older ones


LLM_TOOLS = [open_for_llm, youtube_for_llm, media_for_llm, volume_change_for_llm,
             volume_set_for_llm, mute_for_llm, battery_for_llm, time_for_llm, date_for_llm,
             reminder_set_for_llm, reminder_list_for_llm, reminder_cancel_for_llm,
             weather_for_llm, search_for_llm, chat_find_for_llm]
