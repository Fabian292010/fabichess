"""Migration: importing a copy of the old web app's SQLite database.

The old database is never opened for writing and never modified: the
importer copies it into imports/ first, reads the copy's source only
through a read-only connection, and the fixture file must be
byte-identical after the import. Re-importing is idempotent.
"""

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from app.core.database import SessionLocal
from app.features.games.models import Game
from app.features.plan.models import PlanProgress
from app.migrations.import_web_db import import_web_db


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_old_db(path: Path) -> None:
    """A synthetic copy of the old web app's database, with the table
    shapes the importer understands: task_completions (plan progress),
    game_analyses (analysis JSON keyed by game URL) and user_settings."""
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE task_completions (day INTEGER PRIMARY KEY, "
        "completed_date TEXT NOT NULL)"
    )
    conn.executemany(
        "INSERT INTO task_completions VALUES (?, ?)",
        [(1, "2026-11-28"), (2, "2026-11-29"), (3, "2026-11-30")],
    )
    conn.execute(
        "CREATE TABLE game_analyses (url TEXT PRIMARY KEY, "
        "analysis_json TEXT NOT NULL, analysed_at INTEGER NOT NULL)"
    )
    conn.execute(
        "INSERT INTO game_analyses VALUES (?, ?, ?)",
        (
            "https://www.chess.com/game/live/1",
            json.dumps({"moves": [], "precision": {"white": 90.0}}),
            1796000000,
        ),
    )
    conn.execute(
        "CREATE TABLE user_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )
    conn.executemany(
        "INSERT INTO user_settings VALUES (?, ?)",
        [
            ("chesscom_username", "Chesslayer15"),
            ("lichess_username", "gamerpro344"),
        ],
    )
    conn.execute(
        "CREATE TABLE puzzle_results (puzzle_id TEXT PRIMARY KEY, "
        "solved INTEGER NOT NULL)"
    )
    conn.execute("INSERT INTO puzzle_results VALUES ('abc', 1)")
    conn.commit()
    conn.close()


@pytest.fixture(autouse=True)
def _clean_shared_tables():
    """Tests share one throwaway database (conftest): leave no rows
    behind, or the plan streak tests in other files count them."""
    from app.migrations.models import ImportedSetting

    yield
    with SessionLocal() as session:
        session.query(Game).delete()
        session.query(PlanProgress).delete()
        session.query(ImportedSetting).delete()
        session.commit()


@pytest.fixture()
def old_db(tmp_path):
    path = tmp_path / "app-old.db"
    _make_old_db(path)
    return path


def _seed_game(session):
    # Tests share one throwaway database (conftest), so clear the
    # rows this test owns before seeding.
    session.query(Game).delete()
    session.query(PlanProgress).delete()
    from app.migrations.models import ImportedSetting

    session.query(ImportedSetting).delete()
    session.commit()
    session.add(
        Game(
            source="chesscom",
            username="chesslayer15",
            white_username="Chesslayer15",
            black_username="MethuenFlash",
            user_color="white",
            opponent="MethuenFlash",
            result="1-0",
            end_time=1796000000,
            url="https://www.chess.com/game/live/1",
            pgn="1. e4 e5 1-0",
        )
    )
    session.commit()


def test_import_creates_rows_and_leaves_source_untouched(old_db, tmp_path):
    before = _sha256(old_db)
    with SessionLocal() as session:
        _seed_game(session)
        report = import_web_db(old_db, copy_dir=tmp_path / "imports")
    assert _sha256(old_db) == before
    assert report["plan_imported"] == 3
    assert report["analyses_imported"] == 1
    assert report["settings_imported"] == 2
    assert report["skipped_tables"]["puzzle_results"] == 1
    with SessionLocal() as session:
        days = {r[0] for r in session.query(PlanProgress.day).all()}
        assert days == {1, 2, 3}
        game = session.query(Game).first()
        assert game.analysis_status == "done"
        assert json.loads(game.analysis_json)["precision"] == {"white": 90.0}


def test_import_is_idempotent(old_db, tmp_path):
    with SessionLocal() as session:
        _seed_game(session)
        import_web_db(old_db, copy_dir=tmp_path / "imports")
        report = import_web_db(old_db, copy_dir=tmp_path / "imports")
    assert report["plan_imported"] == 0
    assert report["analyses_imported"] == 0
    assert report["settings_imported"] == 0
    with SessionLocal() as session:
        assert session.query(PlanProgress).count() == 3


def test_import_without_known_tables_reports_empty(tmp_path):
    path = tmp_path / "empty.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE something_else (id INTEGER)")
    conn.commit()
    conn.close()
    with SessionLocal() as session:
        report = import_web_db(path, copy_dir=tmp_path / "imports")
    assert report["plan_imported"] == 0
    assert report["analyses_imported"] == 0
    assert report["settings_imported"] == 0


def test_import_skips_non_numeric_day_value(tmp_path):
    """A task_id like "day-1" must not crash the whole import: the bad
    row is counted as skipped and the other rows are still imported."""
    path = tmp_path / "old-strange.db"
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE task_completions (task_id TEXT PRIMARY KEY, "
        "completed_date TEXT NOT NULL)"
    )
    conn.executemany(
        "INSERT INTO task_completions VALUES (?, ?)",
        [
            ("day-1", "2026-11-28"),
            ("5", "2026-11-29"),
            ("6", "2026-11-30"),
        ],
    )
    conn.commit()
    conn.close()
    with SessionLocal() as session:
        report = import_web_db(path, copy_dir=tmp_path / "imports")
    assert report["plan_imported"] == 2
    assert report["plan_skipped"] == 1
    with SessionLocal() as session:
        days = {r[0] for r in session.query(PlanProgress.day).all()}
        assert days == {5, 6}
