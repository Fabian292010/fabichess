"""Lichess-style puzzles from a curated sample of the Lichess puzzle
database (CC0, official Lichess ratings — see puzzles.json).

The solution is never sent to the client. A try is validated with
python-chess: an illegal move is rejected and the position is
unchanged (the frontend reverts the piece at ~300 ms, like Lichess);
a legal but wrong move fails the attempt and restarts it; a correct
move advances the line and the server immediately plays the
opponent's reply, returning it as next_move.
"""

import json
import random
from functools import lru_cache
from pathlib import Path

from app.chess_logic.board import BoardService, IllegalMoveError
from app.features.puzzles.models import PuzzleAttempt, PuzzleSeen

DATA_PATH = Path(__file__).parent / "data" / "puzzles.json"
RATING_WINDOW = 200

_board = BoardService()


@lru_cache(maxsize=1)
def load_puzzles() -> list[dict]:
    """Curated puzzles, sorted by rating. Cached: data, never runtime."""
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    return sorted(data["puzzles"], key=lambda p: p["rating"])


def public(puzzle: dict) -> dict:
    """What the client may see: everything except the solution."""
    return {k: v for k, v in puzzle.items() if k != "solution"}


def get_puzzle(puzzle_id: str) -> dict | None:
    for puzzle in load_puzzles():
        if puzzle["id"] == puzzle_id:
            return puzzle
    return None


def _filtered_candidates(
    theme: str | None = None, rating: int | None = None
) -> list[dict]:
    """Puzzles matching the filters. The rating window is ±RATING_WINDOW
    around the requested rating, but its centre is clamped to the
    available rating range first: a request below the lowest puzzle
    (e.g. Fabián's 1354 vs a 1410–1580 sample) must not strand the
    highest-rated puzzles above rating + RATING_WINDOW."""
    candidates = load_puzzles()
    if theme is not None:
        candidates = [p for p in candidates if theme in p["themes"]]
    if rating is not None and candidates:
        lo = min(p["rating"] for p in candidates)
        hi = max(p["rating"] for p in candidates)
        centre = min(max(rating, lo), hi)
        candidates = [
            p for p in candidates if abs(p["rating"] - centre) <= RATING_WINDOW
        ]
    return candidates


def pick_puzzle(
    theme: str | None = None, rating: int | None = None
) -> dict | None:
    """A puzzle matching the filters, or None. Stateless variant of
    PuzzleService.pick: no no-repeat tracking. Prefer the service
    method, which persists seen puzzles."""
    candidates = _filtered_candidates(theme=theme, rating=rating)
    if not candidates:
        return None
    return random.choice(candidates)


class PuzzleService:
    """One attempt at a time per puzzle, tracked in the database."""

    def __init__(self, session):
        self.session = session

    def pick(
        self, theme: str | None = None, rating: int | None = None
    ) -> dict | None:
        """A puzzle matching the filters, or None. No repeat until
        exhausted: picks only among matching puzzles not yet seen
        (persisted in puzzle_seen); when every matching puzzle has
        been seen, the seen record for that set is cleared and a new
        cycle starts."""
        candidates = _filtered_candidates(theme=theme, rating=rating)
        if not candidates:
            return None
        ids = [p["id"] for p in candidates]
        seen = {
            row[0]
            for row in self.session.query(PuzzleSeen.puzzle_id)
            .filter(PuzzleSeen.puzzle_id.in_(ids))
            .all()
        }
        unseen = [p for p in candidates if p["id"] not in seen]
        if not unseen:
            self.session.query(PuzzleSeen).filter(
                PuzzleSeen.puzzle_id.in_(ids)
            ).delete(synchronize_session=False)
            self.session.commit()
            unseen = candidates
        chosen = random.choice(unseen)
        self.session.add(PuzzleSeen(puzzle_id=chosen["id"]))
        self.session.commit()
        return chosen

    def try_move(self, puzzle_id: str, uci: str) -> dict:
        puzzle = get_puzzle(puzzle_id)
        if puzzle is None:
            raise ValueError(f"puzzle not found: {puzzle_id}")
        uci = uci.strip().lower()
        attempt = (
            self.session.query(PuzzleAttempt)
            .filter_by(puzzle_id=puzzle_id)
            .first()
        )
        if attempt is None:
            attempt = PuzzleAttempt(
                puzzle_id=puzzle_id, ply=0, fen=puzzle["fen"]
            )
            self.session.add(attempt)
            self.session.commit()
        solution = puzzle["solution"]
        try:
            fen_after_user = _board.apply_move(attempt.fen, uci)
        except IllegalMoveError:
            return {
                "legal": False,
                "correct": False,
                "solved": False,
                "fen": attempt.fen,
                "next_move": None,
            }
        if uci != solution[attempt.ply]:
            # Legal but wrong: the attempt fails and restarts.
            self.session.delete(attempt)
            self.session.commit()
            return {
                "legal": True,
                "correct": False,
                "solved": False,
                "fen": puzzle["fen"],
                "next_move": None,
            }
        ply = attempt.ply + 1
        if ply >= len(solution):
            self.session.delete(attempt)
            self.session.commit()
            return {
                "legal": True,
                "correct": True,
                "solved": True,
                "fen": fen_after_user,
                "next_move": None,
            }
        # Opponent's reply, played by the server immediately.
        reply = solution[ply]
        fen_after_reply = _board.apply_move(fen_after_user, reply)
        attempt.ply = ply + 1
        attempt.fen = fen_after_reply
        self.session.commit()
        return {
            "legal": True,
            "correct": True,
            "solved": False,
            "fen": fen_after_reply,
            "next_move": reply,
        }
