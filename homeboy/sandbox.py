"""Import this first to work with temporary data instead of your own.

Used by the tests and evals. They get an empty data folder and their own section
("schema") in the database, which is deleted at the end. So they can't see or change
your real chats, reminders and settings.
"""
import atexit
import os
import secrets
import tempfile
from pathlib import Path

from dotenv import dotenv_values

from homeboy import storage

# From your own data we only need to know where the database is.
if "HOMEBOY_DATABASE_URL" not in os.environ:
    os.environ["HOMEBOY_DATABASE_URL"] = dotenv_values(storage.keys_file()).get("HOMEBOY_DATABASE_URL") or ""

storage.DATA_FOLDER = Path(tempfile.mkdtemp(prefix="homeboy-test-"))
storage.SCHEMA = "test_" + secrets.token_hex(6)


@atexit.register
def _clean_up() -> None:
    if storage._connection is not None:
        storage._connection.execute(f'DROP SCHEMA "{storage.SCHEMA}" CASCADE')
