"""Homeboy's tools: things it can do on your PC or look up online.

The router (router.py) decides which tool the user wants. This file lists every
tool, with two notes about each one:

  ask_first: a mistake would be hard to undo, so Homeboy asks "should I go ahead?"
             and only does it if you clearly say yes. (No tool needs this yet.
             Anything like closing apps, sending messages or shutting down must.)
  looks_up:  it fetches information online, so Homeboy says "One sec." first,
             and the LLM turns the facts into the answer.
"""
from dataclasses import dataclass
from typing import Callable

from homeboy.tools import apps, memory, pc, reminders, search, weather
from homeboy.tools.base import Result


@dataclass
class Tool:
    run: Callable[..., Result]
    description: str         # what it does, for the "should I go ahead?" question
    ask_first: bool = False
    looks_up: bool = False


TOOLS = {
    "open":            Tool(apps.open_thing, "open {name}"),
    "youtube":         Tool(apps.play_on_youtube, "play {query} on YouTube"),
    "media":           Tool(pc.media, "press the {button} media key"),
    "volume_change":   Tool(pc.change_volume, "turn the volume {direction}"),
    "volume_set":      Tool(pc.set_volume, "set the volume to {percent}"),
    "mute":            Tool(pc.mute, "mute or unmute"),
    "battery":         Tool(pc.battery, "check the battery"),
    "time":            Tool(pc.time_now, "tell the time"),
    "date":            Tool(pc.date_today, "tell the date"),
    "reminder_set":    Tool(reminders.set_reminder, "set a reminder"),
    "reminder_list":   Tool(reminders.list_reminders, "list your reminders"),
    "reminder_cancel": Tool(reminders.cancel_reminders, "cancel your reminders"),
    "memory_save":     Tool(memory.save_memory, "remember that"),
    "memory_list":     Tool(memory.list_memories, "tell you what I remember"),
    "memory_forget":   Tool(memory.forget_memory, "forget that"),
    "memory_forget_all": Tool(memory.forget_everything, "forget everything I remember about you",
                              ask_first=True),
    "weather":         Tool(weather.weather, "check the weather", looks_up=True),
    "search":          Tool(search.search, "search the web for {query}", looks_up=True),
}
