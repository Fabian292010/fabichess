"""Games API: import from Chess.com, list, analyse, review.

Analysis runs in a background thread (a game takes seconds to minutes
at depth 13); the review endpoint reports status + progress until it
is done. The official Chess.com accuracy, when present, is shown
labelled "official"; the app-calculated precision is labelled
"Precisión (Stockfish, en la app)". No estimated Elo is ever shown.
"""

import threading

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.database import SessionLocal
from app.features.analysis.service import analyse_game, load_review
from app.features.games.chesscom import (
    ChessComError,
    fetch_recent_games,
    game_to_record,
)
from app.features.games.models import Game

router = APIRouter()

# Analyses share one Stockfish process, so at most one may run at a
# time. The lock is held by the background thread for the whole
# analysis; a second start while it is held is rejected with 409.
_analysis_lock = threading.Lock()


def get_engine():
    """The shared Stockfish engine (deferred import: main owns it)."""
    from app.main import engine

    return engine


def _summary(game: Game) -> dict:
    return {
        "id": game.id,
        "opponent": game.opponent,
        "user_color": game.user_color,
        "result": game.result,
        "end_time": game.end_time,
        "opening": game.opening_name,
        "url": game.url,
        "accuracy_white": (
            {"value": game.accuracy_white, "label": "official"}
            if game.accuracy_source == "official"
            and game.accuracy_white is not None
            else None
        ),
        "accuracy_black": (
            {"value": game.accuracy_black, "label": "official"}
            if game.accuracy_source == "official"
            and game.accuracy_black is not None
            else None
        ),
        "analysis_status": game.analysis_status,
        "analysis_progress": game.analysis_progress,
    }


class ImportRequest(BaseModel):
    source: str = "chesscom"
    username: str


@router.post("/api/games/import")
def import_games(req: ImportRequest) -> dict:
    if req.source != "chesscom":
        raise HTTPException(
            status_code=400, detail=f"unknown source: {req.source!r}"
        )
    # Chess.com usernames are case-insensitive: store and list under
    # one lowercase form, so "chesslayer15" and "Chesslayer15" do not
    # split the list in two.
    username = req.username.strip().lower()
    try:
        games_json = fetch_recent_games(username)
    except ChessComError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    imported = 0
    with SessionLocal() as session:
        for game_json in games_json:
            record = game_to_record(game_json, username)
            if not record["pgn"] or not record["url"]:
                continue
            existing = (
                session.query(Game)
                .filter_by(source="chesscom", url=record["url"])
                .first()
            )
            if existing is not None:
                continue
            session.add(Game(**record))
            imported += 1
        session.commit()
        games = (
            session.query(Game)
            .filter_by(source="chesscom", username=username)
            .order_by(Game.end_time.desc())
            .limit(50)
            .all()
        )
        summaries = [_summary(g) for g in games]
    return {"imported": imported, "games": summaries}


@router.get("/api/games")
def list_games() -> dict:
    with SessionLocal() as session:
        games = (
            session.query(Game).order_by(Game.end_time.desc()).limit(50).all()
        )
        return {"games": [_summary(g) for g in games]}


def _run_analysis(game_id: int) -> None:
    try:
        with SessionLocal() as session:
            game = session.get(Game, game_id)
            if game is None:
                return
            try:
                analyse_game(session, game, get_engine())
            except Exception:
                # analyse_game already set status "error" and committed;
                # any other failure must not leave the lock held or the
                # thread dying silently. Belt and braces: mark error.
                try:
                    game.analysis_status = "error"
                    session.commit()
                except Exception:
                    pass
    finally:
        _analysis_lock.release()


@router.post("/api/games/{game_id}/analyse", status_code=202)
def start_analysis(game_id: int) -> dict:
    with SessionLocal() as session:
        game = session.get(Game, game_id)
        if game is None:
            raise HTTPException(status_code=404, detail="game not found")
        if game.analysis_status == "done":
            return {"status": "done", "progress": 100}
        if game.analysis_status == "running":
            return {"status": "running", "progress": game.analysis_progress}
        if not _analysis_lock.acquire(blocking=False):
            raise HTTPException(
                status_code=409, detail="another analysis is running"
            )
        game.analysis_status = "running"
        game.analysis_progress = 0
        session.commit()
    thread = threading.Thread(
        target=_run_analysis, args=(game_id,), daemon=True
    )
    thread.start()
    return {"status": "running", "progress": 0}


@router.get("/api/games/{game_id}/review")
def get_review(game_id: int, filter: str = "all") -> dict:
    with SessionLocal() as session:
        game = session.get(Game, game_id)
        if game is None:
            raise HTTPException(status_code=404, detail="game not found")
        if game.analysis_status != "done":
            return {
                "status": game.analysis_status,
                "progress": game.analysis_progress,
            }
        review = load_review(game)
    if review is None:
        return {"status": "error", "progress": 0}
    jump_to: list[int] = []
    if filter == "mistakes":
        jump_to = [
            m["ply"]
            for m in review["moves"]
            if m["sign"] in ("Error", "Error grave", "Ocasión perdida")
        ]
    elif filter == "brilliant":
        jump_to = [
            m["ply"] for m in review["moves"] if m["sign"] == "Brillante"
        ]
    elif filter != "all":
        raise HTTPException(status_code=400, detail=f"unknown filter: {filter!r}")
    review = dict(review)
    review["status"] = "done"
    review["jump_to"] = jump_to
    return review
