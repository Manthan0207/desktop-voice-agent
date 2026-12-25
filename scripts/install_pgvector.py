"""Adds pgvector (search by meaning) to PostgreSQL 16 on Windows, without a C++ compiler.

Run it once in a terminal opened with "Run as administrator", because it writes into
PostgreSQL's folder in Program Files:

    cd C:\\homeboy
    uv run --with zstandard python scripts/install_pgvector.py

It downloads the ready-built version from conda-forge, checks that it's exactly the file
we tested, and copies only pgvector's own files. PostgreSQL doesn't need a restart.
Other versions or systems: https://github.com/pgvector/pgvector#installation
"""
import hashlib
import io
import sys
import tarfile
import zipfile
from pathlib import Path

import requests
import zstandard

ADDRESS = "https://conda.anaconda.org/conda-forge/win-64/pgvector-0.8.6-h2466b09_0.conda"
SHA256 = "5730998991a2b7349c4253ed7881f339bd43d005949b655edc616cca8caf21dd"
POSTGRES = Path(r"C:\Program Files\PostgreSQL\16")


def main() -> None:
    postgres = Path(sys.argv[1]) if len(sys.argv) > 1 else POSTGRES
    if not (postgres / "share" / "extension").is_dir():
        sys.exit(f"There's no PostgreSQL 16 in {postgres}. Give its folder as an argument.")

    print("Downloading pgvector 0.8.6...")
    reply = requests.get(ADDRESS, timeout=60)
    reply.raise_for_status()
    if hashlib.sha256(reply.content).hexdigest() != SHA256:
        sys.exit("The download isn't the file we expected, so nothing was installed.")

    try:
        for name, data in files_in(reply.content):
            folder = postgres / "lib" if name == "vector.dll" else postgres / "share" / "extension"
            (folder / name).write_bytes(data)
    except PermissionError:
        sys.exit("Windows didn't allow it. Open the terminal with \"Run as administrator\" and try again.")
    print("Done. Now set up the database:  uv run python -m homeboy.setup_database")


def files_in(package: bytes):
    """The files PostgreSQL needs, as (name, contents). The package is a zip with a .tar.zst inside."""
    with zipfile.ZipFile(io.BytesIO(package)) as outer:
        inner = next(name for name in outer.namelist() if name.startswith("pkg-"))
        unpacked = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(outer.read(inner))).read()
    with tarfile.open(fileobj=io.BytesIO(unpacked)) as tar:
        for member in tar.getmembers():
            name = Path(member.name).name  # only the name: nothing can end up in another folder
            if name == "vector.dll" or (name.startswith("vector") and name.endswith((".sql", ".control"))):
                yield name, tar.extractfile(member).read()


if __name__ == "__main__":
    main()
