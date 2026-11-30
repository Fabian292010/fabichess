"""Puzzle attempt state: where the user is inside a puzzle's line.

One row per puzzle in progress. The solution alternates user move /
opponent reply; ply is the index of the next expected user move in
the solution, and fen is the position after the last played move
(including the server's opponent reply). A wrong move deletes the
row: the attempt restarts from the puzzle's initial position.
"""

from sqlalchemy import Column, Integer, String

from app.core.database import Base


class PuzzleAttempt(Base):
    __tablename__ = "puzzle_attempts"

    puzzle_id = Column(String, primary_key=True)
    ply = Column(Integer, nullable=False, default=0)
    fen = Column(String, nullable=False)


class PuzzleSeen(Base):
    """Puzzles already picked: a puzzle is not picked again until every
    puzzle matching the current filter has been seen once. One row per
    puzzle; rows are cleared for the matching set when a cycle ends."""

    __tablename__ = "puzzle_seen"

    puzzle_id = Column(String, primary_key=True)
