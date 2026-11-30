"""Tests for StockfishEngine. Skipped when no Stockfish binary is present."""

import os
import shutil

import chess
import pytest
from sqlalchemy import create_engine as sa_create_engine
from sqlalchemy.orm import sessionmaker

from app.chess_logic.board import BoardService
from app.core.database import Base
from app.engine.eval_cache import EvalCache
from app.engine.stockfish import StockfishEngine, elo_to_skill_level

START_FEN = chess.STARTING_FEN
# Légal Trap position (after 1.e4 e5 2.Nf3 Nc6 3.Bc4 d6 4.Nc3 Bg4 5.h3
# Bh5), verified with fresh Stockfish processes: full strength always
# gives g2g4 (+133), Skill Level 1 always gives f3e5 (+175). Flat
# middlegame positions do not separate reliably — their top moves are
# within a few centipawns and multi-threaded search flips between them
# run to run even at full strength.
TACTICAL_FEN = (
    "r2qkbnr/ppp2ppp/2np4/4p2b/2B1P3/2N2N1P/PPPP1PP1/R1BQK2R w KQkq - 1 6"
)
HAS_ENGINE = shutil.which("stockfish") is not None or bool(
    os.environ.get("STOCKFISH_PATH")
)
skip_no_engine = pytest.mark.skipif(not HAS_ENGINE, reason="no Stockfish binary")


def _isolated_cache(tmp_path, name: str) -> EvalCache:
    """An EvalCache on its own throwaway DB, so one engine's analyse
    can never return another engine's cached lines."""
    db = sa_create_engine(f"sqlite:///{tmp_path}/{name}.db")
    Base.metadata.create_all(bind=db)
    return EvalCache(session_factory=sessionmaker(bind=db))


def test_elo_to_skill_level_mapping():
    assert elo_to_skill_level(800) == 0
    assert elo_to_skill_level(1900) == 20
    assert elo_to_skill_level(840) == 1
    assert elo_to_skill_level(1350) == 10
    assert elo_to_skill_level(100) == 0
    assert elo_to_skill_level(3000) == 20


@skip_no_engine
def test_analyse_returns_best_move():
    service = BoardService()
    with StockfishEngine() as engine:
        lines = engine.analyse(START_FEN, depth=13, multipv=3)
    assert len(lines) == 3
    first = lines[0]
    assert first.best_move in service.legal_moves(START_FEN)
    assert first.score_cp is not None or first.mate is not None


@skip_no_engine
def test_play_move_returns_legal_move():
    service = BoardService()
    with StockfishEngine() as engine:
        move = engine.play_move(START_FEN, elo=840)
    assert move in service.legal_moves(START_FEN)


@skip_no_engine
def test_analyse_full_strength_after_play_move(tmp_path):
    """Regression: a sparring game at Elo 840 must not weaken later
    analysis on the same shared engine process."""
    with StockfishEngine(cache=_isolated_cache(tmp_path, "ref")) as ref:
        ref_lines = ref.analyse(TACTICAL_FEN, depth=13, multipv=1)
    with StockfishEngine(cache=_isolated_cache(tmp_path, "spar")) as engine:
        engine.play_move(START_FEN, elo=840)
        lines = engine.analyse(TACTICAL_FEN, depth=13, multipv=1)
    assert len(lines) == 1
    assert lines[0].best_move == ref_lines[0].best_move
    assert lines[0].mate == ref_lines[0].mate
    # Exact centipawn equality is not stable: Stockfish's multi-threaded
    # search is nondeterministic run to run (observed ±12 cp on this
    # position even at full strength, from hash state). A weakened engine
    # picks a different best move (f3e5, +175) on this position; full
    # strength picks g2g4 (+133), so the best move plus a score band
    # wider than the noise but narrower than the 42 cp skill gap is the
    # meaningful assertion.
    assert lines[0].score_cp is not None and ref_lines[0].score_cp is not None
    assert abs(lines[0].score_cp - ref_lines[0].score_cp) <= 25
