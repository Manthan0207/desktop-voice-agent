"""Open apps, websites and YouTube videos.

Apps come from the Windows Start Menu list (the same list you see when you press
the Windows key), so any installed app can be opened, Store apps included.
Homeboy only ever opens a Start Menu app or a web address. It never runs
other commands.
"""
import json
import re
import subprocess
import threading
import webbrowser
from dataclasses import dataclass

import requests

from homeboy import config
from homeboy.tools.base import Result, act, log

# Start Menu apps: {name in lowercase: (name, app id)}. Filled in by load_app_list().
_apps: dict[str, tuple[str, str]] = {}
_apps_loaded = threading.Event()

# Words in app names that are never what you mean by "open X".
SKIP_WORDS = ("uninstall", "reset", "readme", "release notes", "documentation", "help")


def load_app_list() -> None:
    """Read the Start Menu's app list from Windows. Takes a few seconds."""
    try:
        output = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
            capture_output=True, text=True, timeout=30, encoding="utf-8",
        ).stdout
        for app in json.loads(output):
            _apps[app["Name"].lower()] = (app["Name"], app["AppID"])
    except Exception as error:
        log.warning("couldn't read the app list: %s", error)
    _apps_loaded.set()


def start_loading_app_list() -> None:
    """Read the app list in the background, so it's ready before you ask."""
    threading.Thread(target=load_app_list, daemon=True).start()


def find_app(spoken: str, loose: bool = True) -> tuple[str, str] | None:
    """Find the app the user means. Returns (name, app id), or None if there's no clear match.

    loose: also accept a name with one extra word ("visual studio" -> "Visual Studio Code").
    Matching is strict on purpose: "open zoom" must not open "Remote Zoom In".
    """
    _apps_loaded.wait(timeout=30)
    spoken = config.APP_NICKNAMES.get(spoken, spoken).lower()

    # 1. Exactly the app's name: "notepad" -> "Notepad".
    if spoken in _apps:
        return _apps[spoken]
    if not loose:
        return None

    # 2. All the words you said, in the app's name, with at most one extra word:
    #    "visual studio" -> "Visual Studio Code". Shortest name wins.
    #    Only for two or more words: one word is too vague ("desktop" would
    #    match "Docker Desktop", "editor" would match "Registry Editor").
    said_words = spoken.split()
    if len(said_words) < 2:
        return None
    matches = []
    for name, app in _apps.items():
        if any(word in name for word in SKIP_WORDS):
            continue
        name_words = name.split()
        if all(word in name_words for word in said_words) and len(name_words) - len(said_words) <= 1:
            matches.append((len(name), app))
    if matches:
        return min(matches)[1]
    return None


def find_website(spoken: str) -> str | None:
    """Find the web address the user means ("youtube", "github.com"), or None."""
    if spoken in config.WEBSITES:
        return config.WEBSITES[spoken]

    # Something that looks like a web address: "github.com", "github dot com".
    address = spoken.replace(" dot ", ".").replace(" ", "")
    if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}(/\S*)?", address):
        return "https://" + address
    return None


@dataclass
class Thing:
    """Something that can be opened."""
    kind: str      # "app" or "website"
    name: str      # its proper name, like "Visual Studio Code"
    target: str    # the app id, or the web address
    loose: bool    # True if the name only roughly matched what was said


def find_thing(spoken: str) -> Thing | None:
    """Find what "open <spoken>" means, or None if there's nothing by that name.

    The order matters: an app with exactly that name first ("whatsapp" opens the
    WhatsApp app if you have it), then a known website ("google" is google.com,
    not the Google Chrome app), then an app with a close name, then a web address.
    """
    app = find_app(spoken, loose=False)
    if app is not None:
        return Thing("app", *app, loose=False)
    if spoken in config.WEBSITES:
        return Thing("website", spoken, config.WEBSITES[spoken], loose=False)
    app = find_app(spoken)
    if app is not None:
        return Thing("app", *app, loose=True)
    address = find_website(spoken)
    if address is not None:
        return Thing("website", spoken, address, loose=False)
    return None


def open_thing(name: str) -> Result:
    """Open an app or a website, by the name the user said."""
    thing = find_thing(name)
    if thing is None:
        return Result(say=f"I couldn't find {name} on your PC.")

    if thing.kind == "app":
        # explorer.exe with shell:AppsFolder opens any Start Menu app, desktop or Store.
        act(f"open app {thing.name}",
            lambda: subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{thing.target}"]))
    else:
        act(f"open website {thing.target}", lambda: webbrowser.open(thing.target))
    return Result(say=f"Opening {thing.name}.")


def play_on_youtube(query: str) -> Result:
    """Open the first YouTube video for the search, or the search results if that fails."""
    search_page = "https://www.youtube.com/results?" + requests.compat.urlencode({"search_query": query})
    address = search_page
    try:
        page = requests.get(search_page, timeout=8, headers={"Accept-Language": "en"}).text
        first_video = re.search(r'"videoId":"([\w-]{11})"', page)
        if first_video:
            address = "https://www.youtube.com/watch?v=" + first_video.group(1)
    except requests.RequestException as error:
        log.warning("YouTube search failed, opening the results page instead: %s", type(error).__name__)

    act(f"open website {address}", lambda: webbrowser.open(address))
    return Result(say=f"Playing {query} on YouTube.")
