"""Runs before the tests: keep them away from your real settings and keys.

The data folder (settings database, keys, log) is set to an empty temporary
folder, before any Homeboy file is imported.
"""
import os
import tempfile

os.environ["HOMEBOY_DATA_DIR"] = tempfile.mkdtemp(prefix="homeboy-test-")
