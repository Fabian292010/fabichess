"""Coach API: Aurelio narrates an analysed game, in Spanish."""

from fastapi import APIRouter, HTTPException

from app.core.database import SessionLocal
from app.features.analysis.service import load_review
from app.features.coach.narrate import narrate
from app.features.games.models import Game

router = APIRouter()


@router.get("/api/games/{game_id}/narration")
def get_narration(game_id: int) -> dict:
    with SessionLocal() as session:
        game = session.get(Game, game_id)
        if game is None:
            raise HTTPException(status_code=404, detail="game not found")
        review = load_review(game)
    if review is None:
        raise HTTPException(
            status_code=409, detail="game has not been analysed yet"
        )
    return {"game_id": game_id, "narration": narrate(review)}
