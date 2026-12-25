"""Sets up the database for Homeboy. Run it once, in a terminal:

    uv run python -m homeboy.setup_database

You need PostgreSQL 16 running on this PC, with pgvector added
(scripts/install_pgvector.py). It asks for the password of the "postgres" user, the
one you chose when installing PostgreSQL. That password is only used now, and not saved.

It makes a user and a database, both called "homeboy". That user can only use its own
database, and gets a random password, kept in the .env file in your data folder.

PostgreSQL's usual port is 5432. If yours is another one, add it at the end of the command.
"""
import getpass
import secrets
import sys

import psycopg
from psycopg import sql

from homeboy import storage

NAME = "homeboy"


def set_up(host: str, port: int, admin_password: str) -> None:
    """Make the user and the database, and remember how to reach them. Safe to run again."""
    admin = {"host": host, "port": port, "user": "postgres", "password": admin_password, "autocommit": True}
    password = secrets.token_urlsafe(24)
    name = sql.Identifier(NAME)

    with psycopg.connect(dbname="postgres", **admin) as db:
        exists = db.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (NAME,)).fetchone()
        db.execute(sql.SQL("{} ROLE {} LOGIN PASSWORD {}").format(
            sql.SQL("ALTER" if exists else "CREATE"), name, sql.Literal(password)))
        if not db.execute("SELECT 1 FROM pg_database WHERE datname = %s", (NAME,)).fetchone():
            db.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(name, name))
            db.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(name))

    with psycopg.connect(dbname=NAME, **admin) as db:
        db.execute("CREATE EXTENSION IF NOT EXISTS vector")
        db.execute(sql.SQL("GRANT ALL ON SCHEMA public TO {}").format(name))

    storage.save_key("HOMEBOY_DATABASE_URL", f"postgresql://{NAME}:{password}@{host}:{port}/{NAME}")
    storage.get_setting("anything")  # connects as homeboy, and makes the tables


def main() -> None:
    print("Setting up Homeboy's database in PostgreSQL on this PC.")
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5432
    password = getpass.getpass("Password of the postgres user (you won't see it while typing): ")
    try:
        set_up("127.0.0.1", port, password)
    except psycopg.errors.FeatureNotSupported:
        sys.exit("pgvector isn't added to PostgreSQL yet. See scripts/install_pgvector.py, then run this again.")
    except psycopg.OperationalError as error:
        sys.exit(f"Couldn't connect: {error}")
    print("Done. Homeboy keeps its data there from now on. In pgAdmin you'll find it as the database 'homeboy'.")


if __name__ == "__main__":
    main()
