"""Tests for BoardService — python-chess is the rules authority."""

import chess
import pytest

from app.chess_logic.board import BoardService, IllegalMoveError

START_FEN = chess.STARTING_FEN


def test_legal_move_accepted_and_illegal_rejected():
    service = BoardService()
    new_fen = service.apply_move(START_FEN, "e2e4")
    # The pawn is now on e4: rank 4 of the FEN placement field.
    placement = new_fen.split(" ")[0]
    assert placement.split("/")[4] == "4P3"
    with pytest.raises(IllegalMoveError):
        service.apply_move(START_FEN, "e2e5")


def test_legal_moves_from_start():
    service = BoardService()
    moves = service.legal_moves(START_FEN)
    assert len(moves) == 20
    assert "e2e4" in moves
    assert "e2e5" not in moves


def test_apply_move_returns_new_fen_with_side_to_move_switched():
    service = BoardService()
    new_fen = service.apply_move(START_FEN, "e2e4")
    assert new_fen.split(" ")[1] == "b"
