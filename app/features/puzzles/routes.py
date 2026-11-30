"""Puzzle API: pick one (optionally by theme / near a rating), fetch
one by id, try a move. The solution is never in any response."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.database import SessionLocal
from app.features.puzzles.service import (
    PuzzleService,
    get_puzzle,
    public,
)

router = APIRouter()


@router.get("/api/puzzles")
def get_random_puzzle(theme: str | None = None, rating: int | None = None):
    with SessionLocal() as session:
        puzzle = PuzzleService(session).pick(theme=theme, rating=rating)
    if puzzle is None:
        raise HTTPException(
            status_code=404, detail="no puzzle matches those filters"
        )
    return public(puzzle)


@router.get("/api/puzzles/{puzzle_id}")
def get_one_puzzle(puzzle_id: str):
    puzzle = get_puzzle(puzzle_id)
    if puzzle is None:
        raise HTTPException(status_code=404, detail="puzzle not found")
    return public(puzzle)


class TryRequest(BaseModel):
    uci: str


@router.post("/api/puzzles/{puzzle_id}/try")
def try_puzzle_move(puzzle_id: str, req: TryRequest) -> dict:
    if get_puzzle(puzzle_id) is None:
        raise HTTPException(status_code=404, detail="puzzle not found")
    with SessionLocal() as session:
        return PuzzleService(session).try_move(puzzle_id, req.uci)
