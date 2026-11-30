"""Game analysis: one Stockfish evaluation per position, then signs.

For every ply, the position before the move and the position after it
are both evaluated (the "after" position of one ply is the "before"
position of the next, so each FEN is analysed once and the FEN cache
does the rest). Win% loss is measured from the mover's point of view.
A second analysis of the same game hits the cache for every position
and finishes near-instantly.
"""

import json
import time

import chess

from app.chess_logic.classification import classify_move
from app.chess_logic.pgn import game_positions, parse_pgn
from app.chess_logic.scoring import game_accuracy, move_accuracy, win_percent
from app.engine.stockfish import EngineLine, EngineUnavailableError
from app.features.games.models import Game

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}

PRECISION_LABEL = "Precisión (Stockfish, en la app)"


def _line_win_percent(line: EngineLine) -> float:
    """Win% for White from one engine line (mate handled, never 0/-M0)."""
    if line.mate is not None:
        return 100.0 if line.mate > 0 else 0.0
    if line.score_cp is None:
        return 50.0
    return win_percent(float(line.score_cp))


def _material(board: chess.Board, color: chess.Color) -> int:
    # Kings are priceless: .get(..., 0) keeps them out of the count.
    return sum(
        PIECE_VALUES.get(piece.piece_type, 0)
        for square in chess.SQUARES
        if (piece := board.piece_at(square)) is not None
        and piece.color == color
    )


def _material_lost(fen_before: str, fen_after: str, color: chess.Color) -> int:
    """Points of `color`'s material lost between two positions."""
    return _material(chess.Board(fen_before), color) - _material(
        chess.Board(fen_after), color
    )


def _sacrificed_in_pv(fen_before: str, pv: list[str], mover: chess.Color) -> bool:
    """Sacrifice visible in the engine's principal variation: the
    mover's piece is captured on the opponent's reply in the PV."""
    if len(pv) < 2:
        return False
    board = chess.Board(fen_before)
    try:
        board.push_uci(pv[0])
        fen_after_move = board.fen()
        board.push_uci(pv[1])
    except ValueError:
        return False
    return _material_lost(fen_after_move, board.fen(), mover) >= 3


def _sacrificed(fen_before: str, fen_after_reply: str, mover: chess.Color) -> bool:
    """Real sacrifice: the mover gave up >=3 points of material and it
    was actually lost — i.e. the opponent captured the offered piece
    on the reply. Comparing the mover's own material before vs after
    their own move can never show a sacrifice (a move never removes
    one of the mover's own pieces), so the caller must pass the
    position *after the opponent's reply*, not after the mover's move.
    The evaluation-held check (Win% loss under 2) lives at the call
    site, next to `loss`."""
    return _material_lost(fen_before, fen_after_reply, mover) >= 3


def analyse_game(session, game: Game, engine, depth: int = 13, multipv: int = 3) -> dict:
    """Analyse one game ply by ply; stores the review on the game row.

    Progress is written to the row as it goes, so a client polling the
    review endpoint sees it move. Any failure (engine error, empty
    engine line, corrupt review data, ...) leaves the row as "error"
    instead of stuck at "running": the whole body is wrapped so every
    exception sets status "error" (and commits) before re-raising as
    EngineUnavailableError.
    """
    game.analysis_status = "running"
    game.analysis_progress = 0
    session.commit()

    try:
        return _analyse_game_body(session, game, engine, depth, multipv)
    except EngineUnavailableError:
        game.analysis_status = "error"
        session.commit()
        raise
    except Exception as exc:
        game.analysis_status = "error"
        session.commit()
        raise EngineUnavailableError(f"analysis failed: {exc}") from exc


def _analyse_game_body(session, game: Game, engine, depth: int = 13, multipv: int = 3) -> dict:
    parsed = parse_pgn(game.pgn)
    positions = game_positions(parsed)
    total = len(positions)

    # Evaluate every distinct position once: before each ply + final.
    fens = [p["fen_before"] for p in positions]
    if positions:
        fens.append(positions[-1]["fen_after"])
    evals: dict[str, list[EngineLine]] = {}
    for fen in dict.fromkeys(fens):
        evals[fen] = engine.analyse(fen, depth=depth, multipv=multipv)

    moves: list[dict] = []
    white_accuracies: list[float] = []
    black_accuracies: list[float] = []
    key_moments: list[dict] = []

    for ply, pos in enumerate(positions):
        mover_is_white = ply % 2 == 0
        mover = chess.WHITE if mover_is_white else chess.BLACK
        lines_before = evals[pos["fen_before"]]
        lines_after = evals[pos["fen_after"]]
        best = lines_before[0]
        second = lines_before[1] if len(lines_before) > 1 else None

        win_before_white = _line_win_percent(best)
        win_after_white = _line_win_percent(lines_after[0])
        if mover_is_white:
            win_before, win_after = win_before_white, win_after_white
        else:
            win_before, win_after = 100 - win_before_white, 100 - win_after_white
        loss = max(0.0, win_before - win_after)
        accuracy = move_accuracy(win_before, win_after)

        is_best = pos["uci"] == best.best_move
        # Sacrifice: the offered piece must actually be lost, which
        # only shows after the opponent's reply (next ply's fen_after).
        # On the last ply there is no reply in the game, so fall back
        # to the engine PV: the opponent captures in the PV.
        sacrificed = False
        if is_best and loss < 2:
            if ply + 1 < len(positions):
                sacrificed = _sacrificed(
                    pos["fen_before"], positions[ply + 1]["fen_after"], mover
                )
            else:
                sacrificed = _sacrificed_in_pv(
                    pos["fen_before"], best.pv, mover
                )
        best_win_mover = win_before_white if mover_is_white else 100 - win_before_white
        # Missed win: the best move kept a winning position (>=90%) and
        # the move played gave the win away (<80%). Merely playing a
        # second-best move while already winning is not a missed win.
        missed_win = (not is_best) and best_win_mover >= 90 and win_after < 80
        unique_best = False
        if second is not None and is_best:
            second_win_white = _line_win_percent(second)
            second_win_mover = (
                second_win_white if mover_is_white else 100 - second_win_white
            )
            unique_best = (best_win_mover - second_win_mover) >= 10

        sign = classify_move(
            loss,
            is_best=is_best,
            sacrificed=sacrificed,
            missed_win=missed_win,
            unique_best=unique_best,
        )
        (white_accuracies if mover_is_white else black_accuracies).append(accuracy)

        move = {
            "ply": ply,
            "san": pos["san"],
            "uci": pos["uci"],
            "fen_after": pos["fen_after"],
            "sign": sign,
            "loss": round(loss, 2),
            "accuracy": round(accuracy, 2),
            "best_move": best.best_move,
            "best_line": best.pv,
            "eval_cp": best.score_cp,
            "mate": best.mate,
        }
        moves.append(move)
        if sign in ("Error", "Error grave", "Ocasión perdida", "Brillante") or loss >= 10:
            key_moments.append(
                {"ply": ply, "san": pos["san"], "sign": sign, "loss": round(loss, 2)}
            )
        game.analysis_progress = round((ply + 1) / max(total, 1) * 100)
        if (ply + 1) % 5 == 0 or ply + 1 == total:
            session.commit()

    review = {
        "game_id": game.id,
        "white": game.white_username,
        "black": game.black_username,
        "user_color": game.user_color,
        "result": game.result,
        "opening": game.opening_name,
        "moves": moves,
        "key_moments": key_moments,
        "precision": {
            "white": round(game_accuracy(white_accuracies), 2),
            "black": round(game_accuracy(black_accuracies), 2),
        },
        "precision_label": PRECISION_LABEL,
        "official_accuracy": (
            {"white": game.accuracy_white, "black": game.accuracy_black}
            if game.accuracy_source == "official"
            else None
        ),
    }
    game.analysis_json = json.dumps(review)
    game.analysis_status = "done"
    game.analysis_progress = 100
    game.analysed_at = int(time.time())
    session.commit()
    return review


def load_review(game: Game) -> dict | None:
    if not game.analysis_json:
        return None
    review = json.loads(game.analysis_json)
    # Reviews stored before the user_color fix (Task 1) have no
    # user_color (or None): backfill it from the game row so narration
    # and the review screen label "tú" correctly instead of defaulting
    # to White. The stored JSON is left as-is; re-analysis rewrites it.
    review["user_color"] = review.get("user_color") or game.user_color
    return review
