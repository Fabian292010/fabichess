"""Tests use a throwaway SQLite file, never the dev database."""

import os
import tempfile

_db_dir = tempfile.mkdtemp(prefix="fabichess-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_db_dir}/test.db"
os.environ.setdefault("STOCKFISH_PATH", "bin/stockfish")

# Create the tables once, before any test module imports the app:
# service tests use SessionLocal directly, without app startup.
from app.core.database import init_db

init_db()
