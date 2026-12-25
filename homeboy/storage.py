"""Where Homeboy keeps your personal data.

In a PostgreSQL database (tables.sql):
    settings, reminders, memories and chats.
    Set it up once with:  uv run python -m homeboy.setup_database

In your data folder, C:\\Users\\<you>\\AppData\\Roaming\\Homeboy :
    .env         your API keys (OpenAI, Anthropic, ...) and the database password
    homeboy.log  what Homeboy did
It's separate from the code, so updating the code never touches your data, and
your keys can't end up in git by accident. (HOMEBOY_DATA_DIR uses another folder.)
"""
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import psycopg
from dotenv import load_dotenv, set_key
from pgvector.psycopg import register_vector
from platformdirs import user_data_dir
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

DATA_FOLDER = Path(os.getenv("HOMEBOY_DATA_DIR") or user_data_dir("Homeboy", appauthor=False, roaming=True))

# The tables live in this "schema" (a named section of the database). Tests use their
# own one, so they can never touch your real data.
SCHEMA = os.getenv("HOMEBOY_SCHEMA", "public")

# One connection, kept open: opening one takes 50 ms, a question on an open one 0.2 ms.
_connection = None
_lock = threading.RLock()  # one thread at a time may use it


def keys_file() -> Path:
    return DATA_FOLDER / ".env"


@contextmanager
def database():
    """Use the database for a few reads or writes, in a with block:

        with storage.database() as db:
            db.execute("...")

    When the block ends, the changes are saved: all of them, or none if there was
    an error. Rows come back as dicts: row["text"].
    """
    with _lock:
        connection = _connected()
        with connection.transaction():
            yield connection


def _connected():
    """The open connection. Connects again if Postgres was restarted meanwhile."""
    global _connection
    if _connection is not None:
        try:
            _connection.execute("SELECT 1")
            return _connection
        except psycopg.Error:
            _connection.close()
            _connection = None

    load_dotenv(keys_file())
    address = os.getenv("HOMEBOY_DATABASE_URL")
    if not address:
        raise RuntimeError("The database isn't set up yet. Run: uv run python -m homeboy.setup_database")
    new = psycopg.connect(address, autocommit=True, row_factory=dict_row, connect_timeout=5,
                          options="-c client_min_messages=warning")
    with new.transaction():
        new.execute("SELECT pg_advisory_xact_lock(70116)")  # two programs starting together: one at a time
        if SCHEMA != "public":
            new.execute(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"')
        new.execute(f'SET search_path TO "{SCHEMA}", public')
        new.execute(Path(__file__).with_name("tables.sql").read_text(encoding="utf-8"))
    register_vector(new)
    _connection = new
    return new


def wait_until_ready(seconds: int = 30) -> None:
    """Wait for PostgreSQL. When Homeboy starts with Windows, it can be a little earlier."""
    give_up = time.time() + seconds
    while True:
        try:
            with database():
                return
        except psycopg.OperationalError as error:
            if time.time() > give_up:
                raise RuntimeError("I can't reach my database. Is PostgreSQL running?") from error
            time.sleep(1)


def get_setting(name: str, default=None):
    """Returns a saved setting, or default if it was never saved."""
    with database() as db:
        row = db.execute("SELECT value FROM settings WHERE name = %s", (name,)).fetchone()
    return row["value"] if row else default


def save_setting(name: str, value) -> None:
    """Save a setting. Any value that JSON can hold works: text, numbers, lists..."""
    with database() as db:
        db.execute("""INSERT INTO settings (name, value) VALUES (%s, %s)
                      ON CONFLICT (name) DO UPDATE SET value = excluded.value""", (name, Jsonb(value)))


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
