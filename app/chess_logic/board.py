"""Board rules: python-chess is the only authority on legality."""

import chess


class IllegalMoveError(ValueError):
    """Raised when a move is not legal in the given position."""


class BoardService:
    """Thin wrapper over chess.Board. Never validates moves by hand."""

    def legal_moves(self, fen: str) -> list[str]:
        board = chess.Board(fen)
        return [move.uci() for move in board.legal_moves]

    def apply_move(self, fen: str, uci: str) -> str:
        board = chess.Board(fen)
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            raise IllegalMoveError(f"not a valid UCI move: {uci!r}")
        if move not in board.legal_moves:
            raise IllegalMoveError(f"illegal move {uci!r} in position {fen!r}")
        board.push(move)
        return board.fen()

    def is_game_over(self, fen: str) -> bool:
        return chess.Board(fen).is_game_over()

    def outcome(self, fen: str) -> str | None:
        board = chess.Board(fen)
        result = board.outcome()
        return result.result() if result else None
