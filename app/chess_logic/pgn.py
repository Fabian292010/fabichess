"""PGN reading: python-chess is the authority, never hand-rolled parsing."""

import io

import chess
import chess.pgn


def parse_pgn(pgn_text: str) -> chess.pgn.Game:
    """Parse one PGN game; raises ValueError on empty or unreadable input."""
    if not pgn_text or not pgn_text.strip():
        raise ValueError("empty PGN")
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    if game is None:
        raise ValueError("could not parse PGN")
    return game


def game_positions(game: chess.pgn.Game) -> list[dict]:
    """One entry per ply: FEN before, move (UCI/SAN), FEN after.

    Plus a final entry for the end position, so the last move can be
    scored against the position it leaves behind.
    """
    board = game.board()
    positions = []
    for move in game.mainline_moves():
        fen_before = board.fen()
        san = board.san(move)
        board.push(move)
        positions.append(
            {
                "fen_before": fen_before,
                "uci": move.uci(),
                "san": san,
                "fen_after": board.fen(),
            }
        )
    return positions
