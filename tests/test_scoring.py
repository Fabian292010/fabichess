"""Scoring tests: Win% and move accuracy, Lichess formulas.

Mate is never 0% and never "-M0": a mate in 1 for White is ~100% for
White, not 0. Formulas from the plan's Global Constraints.
"""

import chess
import pytest

from app.chess_logic.scoring import (
    move_accuracy,
    win_percent,
    win_percent_for_score,
)


def test_win_percent_equal_is_50():
    assert win_percent(0) == 50.0


def test_win_percent_positive_favours_white():
    assert win_percent(100) > 50.0
    assert win_percent(-100) < 50.0


def test_win_percent_clamped():
    # Beyond +/-1000 cp the curve is flat; clamping keeps it bounded.
    assert win_percent(100_000) == win_percent(1000)
    assert win_percent(-100_000) == win_percent(-1000)
    assert 0.0 <= win_percent(1000) <= 100.0


def test_mate_in_1_for_white_is_over_99_not_zero():
    score = chess.engine.PovScore(chess.engine.Mate(1), chess.WHITE)
    assert win_percent_for_score(score) > 99.0


def test_mate_in_1_for_black_is_under_1():
    score = chess.engine.PovScore(chess.engine.Mate(-1), chess.WHITE)
    assert win_percent_for_score(score) < 1.0


def test_mate_score_never_zero_for_the_mating_side():
    # Mate for White is ~100% for White; mate for Black is ~0% for White.
    # Neither side's mate is ever reported as 0% for the side delivering it.
    for mate in (1, 2, 5):
        score = chess.engine.PovScore(chess.engine.Mate(mate), chess.WHITE)
        assert win_percent_for_score(score) > 99.0
    for mate in (-1, -3):
        score = chess.engine.PovScore(chess.engine.Mate(mate), chess.WHITE)
        assert win_percent_for_score(score) < 1.0


def test_move_accuracy_zero_loss_is_100():
    # The Lichess formula gives 99.9999 for a 0-loss move.
    assert move_accuracy(60.0, 60.0) == pytest.approx(100.0, abs=0.01)


def test_move_accuracy_grows_loss_lowers_accuracy():
    assert move_accuracy(60.0, 50.0) < move_accuracy(60.0, 58.0)
    assert 0.0 <= move_accuracy(60.0, 0.0) <= 100.0


def test_move_accuracy_gain_is_not_penalised():
    # Playing a move that improves the position is a 0-loss move.
    assert move_accuracy(50.0, 70.0) == pytest.approx(100.0, abs=0.01)
