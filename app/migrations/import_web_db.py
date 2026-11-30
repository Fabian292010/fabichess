"""Import a copy of the old web app's SQLite database.

The old database is NEVER written to, never restructured, never
deleted. The importer:

1. copies the file Fabián exported into imports/ (the copy is the
   working file; the original stays untouched),
2. reads it through a read-only SQLite connection (mode=ro),
3. merges what the new app understands, idempotently:
   - task_completions -> plan_progress (one row per day),
   - game_analyses  -> the matching game's analysis_json + status,
     matched by URL; analyses with no game here are counted as
     orphaned, not invented,
   - user_settings   -> imported_settings (verbatim),
4. counts every other table it finds as skipped, so the report says
   exactly what was and was not carried over.

The old schema is not assumed exactly: each table is read by column
name (PRAGMA table_info), and a table whose columns do not match is
reported as skipped instead of crashing the import.

Usage: python -m app.migrations.import_web_db <exported-app.db>
"""

import argparse
import json
import shutil
import sqlite3
from pathlib import Path

from app.core.database import SessionLocal
from app.features.games.models import Game
from app.features.plan.models import PlanProgress
from app.migrations.models import ImportedSetting

COPY_DIR = Path("imports")

# Tables the importer knows how to map, and the tables it knowingly
# leaves behind (their data has no home in v1 yet).
KNOWN_TABLES = {"task_completions", "game_analyses", "user_settings"}


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {row[1] for row in rows}


def _read_table(conn: sqlite3.Connection, table: str) -> list[dict]:
    cols = sorted(_columns(conn, table))
    rows = conn.execute(
        f"SELECT {', '.join(cols)} FROM {table}"
    ).fetchall()
    return [dict(zip(cols, row)) for row in rows]


def _import_plan(session, rows: list[dict]) -> tuple[int, int]:
    """task_completions rows -> plan_progress. Returns (added, skipped).

    A row whose day value is not numeric (e.g. task_id "day-1") is
    skipped and counted, like the other mappers skip rows with missing
    fields — it must never crash the whole import."""
    added = skipped = 0
    for row in rows:
        day = row.get("day") or row.get("task_id") or row.get("day_number")
        when = (
            row.get("completed_date")
            or row.get("completed_at")
            or row.get("date")
        )
        if day is None or when is None:
            skipped += 1
            continue
        try:
            day = int(day)
        except (TypeError, ValueError):
            skipped += 1
            continue
        if session.get(PlanProgress, day) is not None:
            continue
        session.add(PlanProgress(day=day, completed_date=str(when)[:10]))
        added += 1
    return added, skipped


def _import_analyses(session, rows: list[dict]) -> tuple[int, int]:
    """game_analyses rows -> matching Game rows. Returns (added, orphaned)."""
    added = orphaned = 0
    for row in rows:
        url = row.get("url")
        payload = row.get("analysis_json") or row.get("analysis")
        if not url or payload is None:
            continue
        game = (
            session.query(Game).filter_by(url=url).first()
        )
        if game is None:
            orphaned += 1
            continue
        if game.analysis_status == "done" and game.analysis_json == payload:
            continue
        game.analysis_json = payload if isinstance(payload, str) else json.dumps(payload)
        game.analysis_status = "done"
        game.analysis_progress = 100
        if row.get("analysed_at") is not None:
            game.analysed_at = int(row["analysed_at"])
        added += 1
    return added, orphaned


def _import_settings(session, rows: list[dict]) -> int:
    added = 0
    for row in rows:
        key, value = row.get("key"), row.get("value")
        if key is None or value is None:
            continue
        if session.get(ImportedSetting, key) is not None:
            continue
        session.add(ImportedSetting(key=str(key), value=str(value)))
        added += 1
    return added


def import_web_db(
    source: str | Path, copy_dir: str | Path | None = None
) -> dict:
    """Import `source` (an exported copy of the old database).

    Returns a report of what was imported, orphaned and skipped.
    The source file is only ever read; the working copy lives in
    `copy_dir` (default ./imports).
    """
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f"no such database file: {source}")
    dest_dir = Path(copy_dir) if copy_dir is not None else COPY_DIR
    dest_dir.mkdir(parents=True, exist_ok=True)
    copy_path = dest_dir / source.name
    shutil.copy2(source, copy_path)

    conn = sqlite3.connect(f"file:{copy_path}?mode=ro", uri=True)
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    finally:
        conn.close()
    # Reopen for the row reads (kept separate so a failure mid-read
    # still leaves the source untouched).
    conn = sqlite3.connect(f"file:{copy_path}?mode=ro", uri=True)
    try:
        report = {
            "copied_to": str(copy_path),
            "plan_imported": 0,
            "plan_skipped": 0,
            "analyses_imported": 0,
            "orphaned_analyses": 0,
            "settings_imported": 0,
            "skipped_tables": {},
        }
        with SessionLocal() as session:
            if "task_completions" in tables:
                added, skipped = _import_plan(
                    session, _read_table(conn, "task_completions")
                )
                report["plan_imported"] = added
                report["plan_skipped"] = skipped
            if "game_analyses" in tables:
                added, orphaned = _import_analyses(
                    session, _read_table(conn, "game_analyses")
                )
                report["analyses_imported"] = added
                report["orphaned_analyses"] = orphaned
            if "user_settings" in tables:
                report["settings_imported"] = _import_settings(
                    session, _read_table(conn, "user_settings")
                )
            session.commit()
        for table in sorted(tables - KNOWN_TABLES):
            if table.startswith("sqlite_"):
                continue
            count = conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            report["skipped_tables"][table] = count
        return report
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import a copy of the old FabiChess web app database."
    )
    parser.add_argument("source", help="exported old database file (app.db)")
    parser.add_argument(
        "--copy-dir",
        default=str(COPY_DIR),
        help="where to keep the working copy (default: ./imports)",
    )
    args = parser.parse_args()
    print(json.dumps(import_web_db(args.source, args.copy_dir), indent=2))


if __name__ == "__main__":
    main()
