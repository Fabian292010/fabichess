"""Tests for Lichess-style puzzles.

Puzzles are curated data (puzzles.json, sampled from the Lichess
puzzle database, CC0, with official Lichess ratings). The solution is
never sent to the client. A try is validated with python-chess: an
illegal move is rejected without changing the position, a legal but
wrong move fails the attempt, a correct move advances the line and
the server plays the opponent's reply.
"""

import chess
import pytest
from fastapi.testclient import TestClient

from app.chess_logic.board import BoardService
from app.core.database import SessionLocal
from app.features.puzzles.models import PuzzleSeen
from app.features.puzzles.service import PuzzleService, load_puzzles


def _fresh_puzzle_service():
    """A service with an empty seen record, so a pick cycle is deterministic."""
    session = SessionLocal()
    session.query(PuzzleSeen).delete()
    session.commit()
    return PuzzleService(session)


def test_pick_repeatedly_returns_each_puzzle_once_before_any_repeat():
    service = _fresh_puzzle_service()
    candidates = load_puzzles()
    picked = [service.pick(rating=1354)["id"] for _ in range(len(candidates))]
    assert len(set(picked)) == len(candidates)
    assert set(picked) == {p["id"] for p in candidates}
    # The next pick starts a new cycle instead of returning None.
    assert service.pick(rating=1354) is not None


def test_puzzle_above_1554_is_reachable_at_rating_1354():
    service = _fresh_puzzle_service()
    candidates = load_puzzles()
    picked = [service.pick(rating=1354) for _ in range(len(candidates))]
    assert any(p["rating"] > 1554 for p in picked)
from app.main import app

board = BoardService()


def _first_puzzle():
    return load_puzzles()[0]


def _wrong_legal_move(puzzle):
    solution_first = puzzle["solution"][0]
    for uci in board.legal_moves(puzzle["fen"]):
        if uci != solution_first:
            return uci
    raise AssertionError("no alternative legal move in puzzle position")


def test_puzzle_data_is_curated_and_rated():
    puzzles = load_puzzles()
    assert len(puzzles) >= 10
    for puzzle in puzzles:
        assert puzzle["fen"] and puzzle["solution"]
        assert 1000 <= puzzle["rating"] <= 2000
        assert puzzle["themes"]
        # Every solution move is legal in sequence (python-chess).
        pos = chess.Board(puzzle["fen"])
        for uci in puzzle["solution"]:
            move = chess.Move.from_uci(uci)
            assert move in pos.legal_moves, (puzzle["id"], uci)
            pos.push(move)


def test_get_puzzle_hides_solution():
    puzzle = _first_puzzle()
    with TestClient(app) as client:
        resp = client.get(f"/api/puzzles/{puzzle['id']}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == puzzle["id"]
    assert body["fen"] == puzzle["fen"]
    assert "solution" not in body


def test_filter_by_theme_returns_matching_puzzle():
    with TestClient(app) as client:
        resp = client.get("/api/puzzles", params={"theme": "mateIn1"})
    assert resp.status_code == 200
    assert "mateIn1" in resp.json()["themes"]


def test_unknown_theme_is_404():
    with TestClient(app) as client:
        assert client.get("/api/puzzles", params={"theme": "noSuchTheme"}).status_code == 404


def test_illegal_move_returns_legal_false_and_keeps_position():
    puzzle = _first_puzzle()
    with TestClient(app) as client:
        resp = client.post(
            f"/api/puzzles/{puzzle['id']}/try", json={"uci": "e2e5"}
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["legal"] is False
    assert body["correct"] is False
    assert body["fen"] == puzzle["fen"]


def test_legal_but_wrong_move_returns_correct_false():
    puzzle = _first_puzzle()
    wrong = _wrong_legal_move(puzzle)
    with TestClient(app) as client:
        resp = client.post(
            f"/api/puzzles/{puzzle['id']}/try", json={"uci": wrong}
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["legal"] is True
    assert body["correct"] is False
    assert body["solved"] is False


def test_correct_move_advances_and_returns_opponent_reply():
    puzzle = _first_puzzle()
    assert len(puzzle["solution"]) >= 2  # user move + opponent reply
    with TestClient(app) as client:
        resp = client.post(
            f"/api/puzzles/{puzzle['id']}/try",
            json={"uci": puzzle["solution"][0]},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["legal"] is True
    assert body["correct"] is True
    assert body["solved"] is False
    # The server played the opponent's reply after the correct move.
    assert body["next_move"] == puzzle["solution"][1]
    assert body["fen"] != puzzle["fen"]


def test_solving_a_one_move_puzzle_completes_it():
    puzzles = [p for p in load_puzzles() if len(p["solution"]) == 1]
    assert puzzles, "curated set needs at least one mate-in-1"
    puzzle = puzzles[0]
    with TestClient(app) as client:
        resp = client.post(
            f"/api/puzzles/{puzzle['id']}/try",
            json={"uci": puzzle["solution"][0]},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["correct"] is True
    assert body["solved"] is True


def test_unknown_puzzle_is_404():
    with TestClient(app) as client:
        assert client.get("/api/puzzles/nope").status_code == 404
        assert (
            client.post("/api/puzzles/nope/try", json={"uci": "e2e4"}).status_code
            == 404
        )
