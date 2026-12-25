"""The tray icon: Homeboy's little face next to the clock.

The face shows what it's doing (see icons.py), and a right-click opens the menu:
Settings, Memory, History, Mute the mic, Start with Windows, Quit.

The menu and the animation run on their own threads, so they work while the
assistant is busy listening or talking.
"""
import _thread
import logging
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

import pystray
import requests

from homeboy import config, icons, startup, status

log = logging.getLogger("homeboy")

TITLES = {  # shown when you point at the icon
    "sleeping": f"Homeboy is asleep. Say \"{config.WAKE_WORD}\"",
    "listening": "Homeboy is listening",
    "thinking": "Homeboy is thinking",
    "talking": "Homeboy is talking",
    "muted": "Homeboy: the mic is muted",
}


class AnimatedIcon(pystray.Icon):
    """A tray icon that can change its picture often.

    pystray saves a picture to a temporary file each time it's shown. For an
    animation that runs all day, we do that once per picture and then reuse it.
    """
    loaded = {}  # picture (by its id) -> what Windows calls it

    def _assert_icon_handle(self):
        picture = id(self.icon)
        self._icon_handle = self.loaded.get(picture)
        super()._assert_icon_handle()  # loads it, if it's still missing
        self.loaded[picture] = self._icon_handle

    def _release_icon(self):
        self._icon_handle = None  # keep it loaded: we'll show it again


class Tray:
    def __init__(self) -> None:
        self.animations = {mood: icons.animation(mood) for mood in icons.MOODS}
        self.pages = None  # the running Settings/Memory pages, once opened
        item = pystray.MenuItem
        self.icon = AnimatedIcon(
            "homeboy", self.animations["sleeping"][0], TITLES["sleeping"],
            menu=pystray.Menu(
                item("Settings", lambda: self.open_page("settings")),
                item("Memory", lambda: self.open_page("memory")),
                item("History", lambda: self.open_page("history")),
                pystray.Menu.SEPARATOR,
                item("Mute the mic", self.switch_mute, checked=lambda _: status.muted.is_set()),
                item("Start with Windows", self.switch_startup,
                     checked=lambda _: startup.starts_with_windows()),
                pystray.Menu.SEPARATOR,
                item("Quit", self.quit),
            ),
        )

    def start(self) -> None:
        self.icon.run_detached()
        threading.Thread(target=self._animate, daemon=True).start()

    def stop(self) -> None:
        """Remove the icon, and close the pages if we opened them."""
        self.icon.stop()
        if self.pages is not None:
            self.pages.terminate()

    def notify(self, message: str) -> None:
        """Show a Windows notification: without a terminal, that's how you see problems."""
        try:
            self.icon.notify(message, "Homeboy")
        except Exception as error:
            log.warning("couldn't show a notification: %s", error)

    def _animate(self) -> None:
        """Forever: show the next picture of the current mood."""
        shown_mood = None
        frame = 0
        told, told_at = "", 0.0
        while True:
            # Something wrong? Tell them, but not the same thing over and over.
            if status.problem:
                if status.problem != told or time.time() - told_at > 60:
                    self.notify(status.problem)
                    told, told_at = status.problem, time.time()
                status.problem = ""

            mood = status.mood()
            pictures = self.animations[mood]
            frame = frame + 1 if mood == shown_mood else 0
            try:
                if mood != shown_mood:
                    self.icon.title = TITLES[mood]
                if mood != shown_mood or len(pictures) > 1:
                    self.icon.icon = pictures[frame % len(pictures)]
                shown_mood = mood
            except Exception as error:  # the taskbar is restarting, for example
                log.warning("couldn't update the tray icon: %s", error)
                time.sleep(2)

            # Wait for the next picture, but react quickly when the mood changes.
            next_picture = time.time() + 1 / icons.MOODS[mood][2]
            while time.time() < next_picture and status.mood() == mood:
                time.sleep(0.1)

    # ----- The menu -----

    def switch_mute(self) -> None:
        if status.muted.is_set():
            status.muted.clear()
        else:
            status.muted.set()
        log.info("mic %s", "muted" if status.muted.is_set() else "unmuted")

    def switch_startup(self) -> None:
        startup.start_with_windows(not startup.starts_with_windows())

    def quit(self) -> None:
        """Stop the assistant, the same way Ctrl+C does."""
        log.info("quit from the tray menu")
        _thread.interrupt_main()
        threading.Thread(target=self._force_quit, daemon=True).start()

    def _force_quit(self) -> None:
        """If Homeboy is stuck waiting for something (the internet, say), don't wait for ever."""
        time.sleep(8)
        self.stop()
        os._exit(0)

    def open_page(self, page: str) -> None:
        """Open the Settings, Memory or History page. The first time it takes a few seconds."""
        threading.Thread(target=self._open_page, args=(page,), daemon=True).start()

    def _open_page(self, page: str) -> None:
        if not pages_are_up():
            if self.pages is None or self.pages.poll() is not None:
                self.pages = start_pages()
            for _ in range(60):  # wait up to 30 seconds
                if pages_are_up():
                    break
                time.sleep(0.5)
            else:
                self.notify(f"The {page} page didn't open. Try again in a moment.")
                return
        webbrowser.open(f"http://127.0.0.1:{config.PAGES_PORT}/{page}")


def start_pages() -> subprocess.Popen:
    """Start the Settings and Memory pages in the background, without a window.

    address 127.0.0.1: only this PC can open them, nobody else on your Wi-Fi.
    """
    return subprocess.Popen(
        [str(Path(sys.executable).with_name("python.exe")), "-m", "streamlit", "run", "app.py",
         "--server.port", str(config.PAGES_PORT), "--server.address", "127.0.0.1",
         "--server.headless", "true", "--browser.gatherUsageStats", "false"],
        cwd=startup.PROJECT_FOLDER, creationflags=subprocess.CREATE_NO_WINDOW,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def pages_are_up() -> bool:
    try:
        return requests.get(f"http://127.0.0.1:{config.PAGES_PORT}/_stcore/health", timeout=1).ok
    except requests.RequestException:
        return False


# Run this file on its own to see each face in the tray for a few seconds.
if __name__ == "__main__":
    tray = Tray()
    tray.start()
    for mood in ("sleeping", "listening", "thinking", "talking", "muted"):
        print(mood)
        status.doing = mood
        time.sleep(5)
    tray.stop()
