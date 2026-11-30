"""Tests for game analysis: signs, precision, key moments, cache reuse.

The fake engine returns canned evaluations so the logic is tested
without Stockfish; one real-engine test (skipped without a binary)
pins the cache-reuse behaviour the plan requires.
"""

import os
import shutil
import time
import uuid

import chess
import pytest

from app.core.database import SessionLocal
from app.engine.eval_cache import EvalCacheRow
from app.engine.stockfish import EngineLine, StockfishEngine
from app.features.analysis.service import analyse_game
from app.features.games.models import Game

HAS_ENGINE = shutil.which("stockfish") is not None or bool(
    os.environ.get("STOCKFISH_PATH")
)
skip_no_engine = pytest.mark.skipif(not HAS_ENGINE, reason="no Stockfish binary")

FOOLS_MATE_PGN = (
    '[Event "Live Chess"]\n[Site "Chess.com"]\n[Date "2026.11.29"]\n'
    '[White "Chesslayer15"]\n[Black "rival123"]\n[Result "0-1"]\n'
    '[ECO "A00"]\n[Opening "Van Geet Opening"]\n\n'
    "1. f3 e5 2. g4 Qh4# 0-1"
)


def _fens_for(pgn: str) -> list[str]:
    import chess.pgn
    import io

    game = chess.pgn.read_game(io.StringIO(pgn))
    board = game.board()
    fens = [board.fen()]
    for move in game.mainline_moves():
        board.push(move)
        fens.append(board.fen())
    return fens


class FakeEngine:
    """Canned evaluations per FEN; counts calls so reuse is observable."""

    def __init__(self, lines_by_fen: dict[str, list[EngineLine]]):
        self.lines_by_fen = lines_by_fen
        self.calls: list[str] = []

    def analyse(self, fen, depth=13, multipv=3):
        self.calls.append(fen)
        if fen in self.lines_by_fen:
            return self.lines_by_fen[fen]
        board = chess.Board(fen)
        first = next(iter(board.legal_moves)).uci()
        return [EngineLine(multipv=1, best_move=first, pv=[first], score_cp=0)]


def _fools_mate_engine() -> FakeEngine:
    fens = _fens_for(FOOLS_MATE_PGN)
    return FakeEngine(
        {
            fens[0]: [EngineLine(1, "e2e4", ["e2e4"], score_cp=20)],
            fens[1]: [EngineLine(1, "e7e5", ["e7e5"], score_cp=-30)],
            fens[2]: [EngineLine(1, "d7d5", ["d7d5"], score_cp=-30)],
            fens[3]: [EngineLine(1, "d8h4", ["d8h4"], mate=-1)],
            fens[4]: [EngineLine(1, "", [], mate=-1)],
        }
    )


def _make_game(session, pgn=FOOLS_MATE_PGN):
    game = Game(
        source="chesscom",
        username="Chesslayer15",
        white_username="Chesslayer15",
        black_username="rival123",
        opponent="rival123",
        user_color="white",
        result="0-1",
        end_time=1796000000,
        opening_name="Van Geet Opening",
        url=f"https://www.chess.com/game/live/analysis-fixture-{uuid.uuid4().hex[:8]}",
        pgn=pgn,
        accuracy_white=61.77,
        accuracy_black=90.1,
        accuracy_source="official",
    )
    session.add(game)
    session.commit()
    return game


def test_queen_sacrifice_is_brilliant_through_analyse_game():
    """Qxf7+ where Black captures the queen on the reply must be
    classified Brillante end-to-end (best move + real sacrifice lost
    on the opponent's reply). The old code compared the mover's own
    material before vs after their own move, which can never drop."""
    pgn = (
        '[White "Chesslayer15"]\n[Black "rival123"]\n[Result "*"]\n\n'
        "1. e4 e5 2. Qh5 Nc6 3. Nf3 Nf6 4. Qxf7+ Kxf7 *"
    )
    fens = _fens_for(pgn)
    engine = FakeEngine(
        {
            # Before Qxf7+: queen sac is the best move, eval holds (0 cp).
            fens[6]: [EngineLine(1, "h5f7", ["h5f7", "e8f7"], score_cp=0)],
            # After Qxf7+: king captures the queen.
            fens[7]: [EngineLine(1, "e8f7", ["e8f7"], score_cp=0)],
            fens[8]: [EngineLine(1, "d2d4", ["d2d4"], score_cp=0)],
        }
    )
    with SessionLocal() as session:
        game = _make_game(session, pgn=pgn)
        review = analyse_game(session, game, engine)
    sac = next(m for m in review["moves"] if m["san"] == "Qxf7+")
    assert sac["sign"] == "Brillante"


def test_analysis_error_in_scoring_loop_sets_error_status():
    """An exception in the per-ply scoring loop (here: an empty engine
    line list for the final position) must leave the game "error",
    not stuck at "running" forever."""
    from app.engine.stockfish import EngineUnavailableError

    fens = _fens_for(FOOLS_MATE_PGN)
    lines = _fools_mate_engine().lines_by_fen
    lines[fens[4]] = []  # eval loop stores it fine; scoring loop breaks
    engine = FakeEngine(lines)
    with SessionLocal() as session:
        game = _make_game(session)
        with pytest.raises(EngineUnavailableError):
            analyse_game(session, game, engine)
        session.refresh(game)
        assert game.analysis_status == "error"


def test_winning_move_kept_is_not_a_missed_win():
    """Second-best move while already winning (>80% kept) is not a
    missed win: the old rule flagged every non-best move of the
    winning side, which is what a real game showed (14 false ones)."""
    pgn = (
        '[White "A"]\n[Black "B"]\n[Result "1-0"]\n\n1. e4 e5 1-0'
    )
    fens = _fens_for(pgn)
    engine = FakeEngine(
        {
            fens[0]: [EngineLine(1, "d2d4", ["d2d4"], score_cp=1000)],
            fens[1]: [EngineLine(1, "e7e5", ["e7e5"], score_cp=900)],
            fens[2]: [EngineLine(1, "d7d5", ["d7d5"], score_cp=900)],
        }
    )
    with SessionLocal() as session:
        game = _make_game(session, pgn=pgn)
        review = analyse_game(session, game, engine)
    assert review["moves"][0]["sign"] != "Ocasión perdida"
    assert review["moves"][0]["sign"] == "Excelente"


def test_analyse_game_signs_and_precision():
    with SessionLocal() as session:
        game = _make_game(session)
        review = analyse_game(session, game, _fools_mate_engine())
    assert review["moves"][2]["san"] == "g4"
    assert review["moves"][2]["sign"] == "Error grave"
    assert review["moves"][1]["sign"] == "Mejor"  # e5 was the best move
    assert review["moves"][3]["san"] == "Qh4#"
    assert 0 < review["precision"]["white"] < 100
    assert review["precision"]["black"] > review["precision"]["white"]
    assert review["key_moments"], "the blunder g4 must be a key moment"
    assert any(m["san"] == "g4" for m in review["key_moments"])
    assert review["precision_label"] == "Precisión (Stockfish, en la app)"
    assert review["official_accuracy"]["white"] == 61.77


def test_load_review_backfills_user_color_from_game():
    """Regression, found live in Task 4: a review stored before the
    user_color fix has user_color None, and narration then defaulted
    to White — quoting the opponent's precision as Fabián's when he
    played Black. load_review backfills from the game row."""
    import json

    from app.features.analysis.service import load_review

    with SessionLocal() as session:
        game = _make_game(session)
        game.user_color = "black"
        game.analysis_json = json.dumps(
            {
                "user_color": None,
                "official_accuracy": {"white": 83.59, "black": 90.52},
                "moves": [],
            }
        )
        session.commit()
        review = load_review(game)
    assert review["user_color"] == "black"


def test_analyse_game_marks_done_and_stores_review():
    with SessionLocal() as session:
        game = _make_game(session)
        analyse_game(session, game, _fools_mate_engine())
        session.refresh(game)
        assert game.analysis_status == "done"
        assert game.analysis_progress == 100
        assert game.analysis_json is not None
        assert "Error grave" in game.analysis_json


def test_analyse_game_progress_reported():
    seen: list[int] = []

    class ProgressEngine(FakeEngine):
        def analyse(self, fen, depth=13, multipv=3):
            seen.append(1)
            return super().analyse(fen, depth, multipv)

    with SessionLocal() as session:
        game = _make_game(session)
        analyse_game(session, game, ProgressEngine(_fools_mate_engine().lines_by_fen))
    # 5 positions analysed: before each of the 4 plies + the final one.
    assert len(seen) == 5


@skip_no_engine
def test_analyse_same_game_twice_reuses_fen_cache():
    with SessionLocal() as session:
        game = _make_game(session)
        engine = StockfishEngine(
            path=os.environ.get("STOCKFISH_PATH", "bin/stockfish")
        )
        try:
            start = time.monotonic()
            analyse_game(session, game, engine)
            first = time.monotonic() - start
            with SessionLocal() as s2:
                rows_after_first = s2.query(EvalCacheRow).count()
            start = time.monotonic()
            analyse_game(session, game, engine)
            second = time.monotonic() - start
            with SessionLocal() as s2:
                rows_after_second = s2.query(EvalCacheRow).count()
        finally:
            engine.close()
    assert rows_after_second == rows_after_first, "second run must add no evals"
    assert second < 2.0, f"second run took {second:.2f}s, cache was not reused"
    assert second < first, "cached run must be faster than the first run"
