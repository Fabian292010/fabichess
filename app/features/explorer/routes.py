"""Explorer API: most-played moves for a position, by Elo range.

`rating` accepts one of the web app's ranges ("0-1000", "1100-2000",
"2100-2400"), a single rating, or nothing (all ratings). When the
position has no games, the response says "sin datos todavía" — it never
invents numbers.
"""

import chess
from fastapi import APIRouter, HTTPException

from app.features.explorer.service import ExplorerError, ExplorerService

router = APIRouter()

_explorer = ExplorerService()


@router.get("/api/explorer")
def get_explorer(fen: str = chess.STARTING_FEN, rating: str | None = None):
    try:
        return _explorer.explore(fen, rating=rating)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ExplorerError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
