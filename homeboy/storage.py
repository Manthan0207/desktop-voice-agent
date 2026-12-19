"""Where Homeboy keeps your personal data: settings and reminders (memory later).

Everything lives in one folder, separate from the code:
    Windows:  C:\\Users\\<you>\\AppData\\Roaming\\Homeboy
So updating or re-downloading the code never touches your data, and it can't
end up in git by accident.

In that folder:
    homeboy.db   a small SQLite database (settings, reminders; later memory)
    .env         your API keys (OpenAI, Anthropic, ...)
    homeboy.log  what Homeboy did

Running in a container? Set HOMEBOY_DATA_DIR to a mounted volume, or the data
is lost when the container stops.
"""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from dotenv import set_key
from platformdirs import user_data_dir

DATA_FOLDER = Path(os.getenv("HOMEBOY_DATA_DIR") or user_data_dir("Homeboy", appauthor=False, roaming=True))


def database_file() -> Path:
    return DATA_FOLDER / "homeboy.db"


def keys_file() -> Path:
    return DATA_FOLDER / ".env"


@contextmanager
def database():
    """Open the database for a few reads or writes. Use it in a with block:

        with storage.database() as db:
            db.execute("...")

    When the block ends, the changes are saved (all of them, or none if there
    was an error) and the database is closed.
    """
    DATA_FOLDER.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(database_file())
    try:
        with db:  # saves everything or nothing, even if the program crashes
            db.execute("CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT)")
            yield db
    finally:
        db.close()


def get_setting(name: str, default=None):
    """Returns a saved setting, or default if it was never saved."""
    with database() as db:
        row = db.execute("SELECT value FROM settings WHERE name = ?", (name,)).fetchone()
    return json.loads(row[0]) if row else default


def save_setting(name: str, value) -> None:
    """Save a setting. Any value that JSON can hold works: text, numbers, lists..."""
    with database() as db:
        db.execute("INSERT OR REPLACE INTO settings (name, value) VALUES (?, ?)",
                   (name, json.dumps(value)))


def save_key(name: str, key: str) -> None:
    """Save an API key (like OPENAI_API_KEY) in the .env file in the data folder.

    It's also set for this running program, so it works without a restart.
    """
    DATA_FOLDER.mkdir(parents=True, exist_ok=True)
    keys_file().touch()
    set_key(str(keys_file()), name, key)
    os.environ[name] = key


def key_hint(name: str) -> str:
    """Shows only the end of a saved key, like "...ab12". Empty if there's no key."""
    key = os.getenv(name, "")
    return f"...{key[-4:]}" if key else ""
