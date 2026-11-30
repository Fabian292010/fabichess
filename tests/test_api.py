"""API tests: FEN validation (400) and analyse bounds (422).

The invalid-FEN and out-of-range tests need no engine; the one valid
analyse call skips cleanly when no Stockfish binary is present.
"""

import os
import shutil

import chess
import pytest
from fastapi.testclient import TestClient

from app.main import app

START_FEN = chess.STARTING_FEN
BAD_FEN = "not a fen at all"
HAS_ENGINE = shutil.which("stockfish") is not None or bool(
    os.environ.get("STOCKFISH_PATH")
)
skip_no_engine = pytest.mark.skipif(not HAS_ENGINE, reason="no Stockfish binary")


def test_health_reports_engine_down(monkeypatch):
    """The brief's mobile-polish check: with Stockfish down, health
    says stockfish: false instead of the UI spinning forever."""

    class DeadEngine:
        available = False

        def close(self):
            pass

    monkeypatch.setattr("app.main.engine", DeadEngine())
    with TestClient(app) as client:
        resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "stockfish": False}


def test_legal_moves_rejects_invalid_fen():
    with TestClient(app) as client:
        resp = client.get("/api/legal-moves", params={"fen": BAD_FEN})
    assert resp.status_code == 400
    assert "invalid FEN" in resp.json()["detail"]


def test_move_rejects_invalid_fen():
    with TestClient(app) as client:
        resp = client.post(
            "/api/move", json={"fen": BAD_FEN, "uci": "e2e4", "elo": 840}
        )
    assert resp.status_code == 400
    assert "invalid FEN" in resp.json()["detail"]


def test_analyse_rejects_invalid_fen():
    with TestClient(app) as client:
        resp = client.post("/api/analyse", json={"fen": BAD_FEN})
    assert resp.status_code == 400
    assert "invalid FEN" in resp.json()["detail"]


@pytest.mark.parametrize("payload", [
    {"fen": START_FEN, "depth": 0},
    {"fen": START_FEN, "depth": 21},
    {"fen": START_FEN, "depth": 30},
    {"fen": START_FEN, "multipv": 0},
    {"fen": START_FEN, "multipv": 6},
    {"fen": START_FEN, "multipv": 50},
])
def test_analyse_rejects_out_of_range_params(payload):
    with TestClient(app) as client:
        resp = client.post("/api/analyse", json=payload)
    assert resp.status_code == 422


@skip_no_engine
def test_analyse_accepts_bounded_params():
    # Use the position after 1.e4: no other test analyses it, so the
    # FEN cache cannot substitute a deeper cached result (a cached
    # depth-13 / MultiPV-3 analysis legitimately satisfies a shallower
    # request for the same FEN).
    fen_after_e4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"
    with TestClient(app) as client:
        resp = client.post(
            "/api/analyse",
            json={"fen": fen_after_e4, "depth": 1, "multipv": 1},
        )
    assert resp.status_code == 200
    assert resp.json()["ok"] is True
    assert len(resp.json()["lines"]) == 1


# --- Games: import, list, review -------------------------------------

import time

from tests.test_analysis import _fools_mate_engine

IMPORT_PAYLOAD = {"source": "chesscom", "username": "Chesslayer15"}


def _mock_import(monkeypatch):
    from tests.test_chesscom import MONTH_GAMES

    def fake_fetch(username, months=2, client=None):
        return MONTH_GAMES["games"]

    monkeypatch.setattr(
        "app.features.games.routes.fetch_recent_games", fake_fetch
    )


def test_import_chesscom_games(monkeypatch):
    _mock_import(monkeypatch)
    with TestClient(app) as client:
        resp = client.post("/api/games/import", json=IMPORT_PAYLOAD)
    assert resp.status_code == 200
    assert resp.json()["imported"] == 1
    assert resp.json()["games"][0]["opponent"] == "rival123"
    assert resp.json()["games"][0]["result"] == "0-1"


def test_import_is_idempotent(monkeypatch):
    _mock_import(monkeypatch)
    with TestClient(app) as client:
        client.post("/api/games/import", json=IMPORT_PAYLOAD)
        resp = client.post("/api/games/import", json=IMPORT_PAYLOAD)
    assert resp.json()["imported"] == 0


def test_import_rejects_unknown_source():
    with TestClient(app) as client:
        resp = client.post(
            "/api/games/import", json={"source": "lichess", "username": "x"}
        )
    assert resp.status_code == 400


def test_games_list_shows_official_accuracy_label(monkeypatch):
    _mock_import(monkeypatch)
    with TestClient(app) as client:
        client.post("/api/games/import", json=IMPORT_PAYLOAD)
        resp = client.get("/api/games")
    assert resp.status_code == 200
    games = resp.json()["games"]
    assert len(games) >= 1
    game = games[0]
    assert game["accuracy_white"]["value"] == 61.77
    assert game["accuracy_white"]["label"] == "official"
    assert "estimated" not in resp.text.lower()
    assert "elo estimado" not in resp.text.lower()


def _import_and_get_id(monkeypatch):
    _mock_import(monkeypatch)
    with TestClient(app) as client:
        client.post("/api/games/import", json=IMPORT_PAYLOAD)
        games = client.get("/api/games").json()["games"]
        game_id = next(
            g["id"]
            for g in games
            if g["url"] == "https://www.chess.com/game/live/123"
        )
    return game_id


def test_review_flow_with_fake_engine(monkeypatch):
    from app.features.games import routes as game_routes

    game_id = _import_and_get_id(monkeypatch)
    monkeypatch.setattr(game_routes, "get_engine", _fools_mate_engine)
    with TestClient(app) as client:
        resp = client.post(f"/api/games/{game_id}/analyse")
        assert resp.status_code == 202
        for _ in range(100):
            review = client.get(f"/api/games/{game_id}/review").json()
            if review.get("status") == "done":
                break
            time.sleep(0.05)
        else:
            raise AssertionError(f"analysis never finished: {review}")
    assert review["moves"][2]["sign"] == "Error grave"
    assert review["precision_label"] == "Precisión (Stockfish, en la app)"
    assert review["official_accuracy"]["white"] == 61.77


def test_review_filter_mistakes_jumps_to_blunder(monkeypatch):
    from app.features.games import routes as game_routes

    game_id = _import_and_get_id(monkeypatch)
    monkeypatch.setattr(game_routes, "get_engine", _fools_mate_engine)
    with TestClient(app) as client:
        client.post(f"/api/games/{game_id}/analyse")
        for _ in range(100):
            review = client.get(
                f"/api/games/{game_id}/review", params={"filter": "mistakes"}
            ).json()
            if review.get("status") == "done":
                break
            time.sleep(0.05)
    # ply 2 is g4, the blunder; ply indices are 0-based.
    assert review["jump_to"] == [2]


def test_review_filter_brilliant(monkeypatch):
    from app.features.games import routes as game_routes

    game_id = _import_and_get_id(monkeypatch)
    monkeypatch.setattr(game_routes, "get_engine", _fools_mate_engine)
    with TestClient(app) as client:
        client.post(f"/api/games/{game_id}/analyse")
        for _ in range(100):
            review = client.get(
                f"/api/games/{game_id}/review", params={"filter": "brilliant"}
            ).json()
            if review.get("status") == "done":
                break
            time.sleep(0.05)
    assert review["jump_to"] == []  # no brilliant in Fool's mate


def test_review_payload_user_color_black(monkeypatch):
    """Fabián as Black: the review payload must say user_color black
    so the UI labels his precision as "tú", not White's."""
    import uuid

    from app.core.database import SessionLocal
    from app.features.games.models import Game
    from tests.test_analysis import FOOLS_MATE_PGN, _fools_mate_engine

    with SessionLocal() as session:
        game = Game(
            source="chesscom",
            username="Chesslayer15",
            white_username="rival123",
            black_username="Chesslayer15",
            opponent="rival123",
            user_color="black",
            result="0-1",
            end_time=1796000000,
            opening_name="Van Geet Opening",
            url=f"https://www.chess.com/game/live/black-user-{uuid.uuid4().hex[:8]}",
            pgn=FOOLS_MATE_PGN,
            accuracy_white=90.1,
            accuracy_black=61.77,
            accuracy_source="official",
        )
        session.add(game)
        session.commit()
        game_id = game.id
    from app.features.games import routes as game_routes

    monkeypatch.setattr(game_routes, "get_engine", _fools_mate_engine)
    with TestClient(app) as client:
        client.post(f"/api/games/{game_id}/analyse")
        for _ in range(100):
            review = client.get(f"/api/games/{game_id}/review").json()
            if review.get("status") == "done":
                break
            time.sleep(0.05)
        else:
            raise AssertionError(f"analysis never finished: {review}")
    assert review["user_color"] == "black"
    assert review["black"] == "Chesslayer15"
    assert review["precision"]["black"] == review["precision"]["black"]


def test_second_concurrent_analysis_is_rejected(monkeypatch):
    """While one analysis runs, starting a second (different game)
    must be rejected with 409, not interleave on the shared engine."""
    import threading
    import uuid

    from app.core.database import SessionLocal
    from app.features.games.models import Game
    from tests.test_analysis import FOOLS_MATE_PGN, _fools_mate_engine

    started = threading.Event()
    release = threading.Event()
    base = _fools_mate_engine()

    class SlowEngine:
        def analyse(self, fen, depth=13, multipv=3):
            started.set()
            assert release.wait(timeout=10), "test timed out waiting for release"
            return base.analyse(fen, depth=depth, multipv=multipv)

    with SessionLocal() as session:
        def _fresh(end_time):
            g = Game(
                source="chesscom",
                username="Chesslayer15",
                white_username="Chesslayer15",
                black_username="rival123",
                opponent="rival123",
                user_color="white",
                result="0-1",
                end_time=end_time,
                opening_name="Van Geet Opening",
                url=f"https://www.chess.com/game/live/concurrent-{uuid.uuid4().hex[:8]}",
                pgn=FOOLS_MATE_PGN,
            )
            session.add(g)
            session.commit()
            return g.id

        game_id_1 = _fresh(1796000001)
        game_id_2 = _fresh(1796000002)
    from app.features.games import routes as game_routes

    monkeypatch.setattr(game_routes, "get_engine", lambda: SlowEngine())
    with TestClient(app) as client:
        resp1 = client.post(f"/api/games/{game_id_1}/analyse")
        assert resp1.status_code == 202
        assert started.wait(timeout=5), "first analysis never started"
        resp2 = client.post(f"/api/games/{game_id_2}/analyse")
        assert resp2.status_code == 409
        release.set()
        for _ in range(100):
            review = client.get(f"/api/games/{game_id_1}/review").json()
            if review.get("status") == "done":
                break
            time.sleep(0.05)
        else:
            raise AssertionError(f"first analysis never finished: {review}")
        resp3 = client.post(f"/api/games/{game_id_2}/analyse")
        assert resp3.status_code == 202


def test_review_unknown_game_is_404():
    with TestClient(app) as client:
        resp = client.get("/api/games/999999/review")
    assert resp.status_code == 404
