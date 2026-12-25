"""What Homeboy is doing right now, shared between its parts.

The assistant, the speaker and the microphone code write here, and the tray icon
(tray.py) reads it to pick the right face. Muting goes the other way: the tray
menu sets it, and everything that listens checks it.
"""
import threading

doing = "thinking"  # "sleeping", "listening" or "thinking" (set by assistant.py). It starts by loading.
talking = False     # True while sound is coming out (set by speaker.py)

# Set while the mic is muted: nothing may listen, and nothing half-heard may be used.
muted = threading.Event()

# Something the user should know about, in one clear sentence. The tray shows it as
# a notification: when there's no internet, Homeboy can't say it out loud.
problem = ""


def mood() -> str:
    """The face to show now: a mood from icons.py."""
    if talking:
        return "talking"
    if muted.is_set():
        return "muted"
    return doing
