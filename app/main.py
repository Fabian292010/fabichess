"""FabiChess in Python — FastAPI app.

Serves the API and the static PWA frontend. Stockfish lives on the
server, never on the iPad/Android: without a connection there is no new
analysis, only the FEN cache.
"""

import chess
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.chess_logic.board import BoardService, IllegalMoveError
from app.core.database import init_db
from app.engine.stockfish import EngineUnavailableError, StockfishEngine
from app.features.coach.routes import router as coach_router
from app.features.explorer.routes import router as explorer_router
from app.features.games.routes import router as games_router
from app.features.plan.routes import router as plan_router
from app.features.puzzles.routes import router as puzzles_router

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield
    engine.close()


app = FastAPI(title="FabiChess (Python)", lifespan=lifespan)
app.include_router(coach_router)
app.include_router(explorer_router)
app.include_router(games_router)
app.include_router(plan_router)
app.include_router(puzzles_router)

board_service = BoardService()
engine = StockfishEngine()


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "stockfish": engine.available}


def _validate_fen(fen: str) -> None:
    """Reject a malformed FEN with 400 instead of a 500 from python-chess."""
    try:
        chess.Board(fen)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail=f"invalid FEN: {fen!r} ({exc})"
        )


@app.get("/api/legal-moves")
def legal_moves(fen: str = chess.STARTING_FEN) -> dict:
    """Legal destinations per square, for the board. Server is the authority."""
    _validate_fen(fen)
    moves = board_service.legal_moves(fen)
    dests: dict[str, list[str]] = {}
    for uci in moves:
        dests.setdefault(uci[:2], []).append(uci[2:4])
    return {"fen": fen, "dests": dests}


class MoveRequest(BaseModel):
    fen: str = chess.STARTING_FEN
    uci: str
    elo: int = 840


class MoveResponse(BaseModel):
    fen: str
    engine_move: str | None = None
    engine_fen: str | None = None
    game_over: bool = False
    outcome: str | None = None
    error: str | None = None


@app.post("/api/move", response_model=MoveResponse)
def play_move(req: MoveRequest) -> MoveResponse:
    """Play the user's move, then let Stockfish (limited by Elo) reply.

    The server revalidates every move with python-chess; an illegal move
    is rejected here even if the frontend let it through.
    """
    _validate_fen(req.fen)
    try:
        fen = board_service.apply_move(req.fen, req.uci)
    except IllegalMoveError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if board_service.is_game_over(fen):
        return MoveResponse(
            fen=fen, game_over=True, outcome=board_service.outcome(fen)
        )
    try:
        engine_move = engine.play_move(fen, elo=req.elo)
    except EngineUnavailableError as exc:
        return MoveResponse(fen=fen, error=str(exc))
    engine_fen = board_service.apply_move(fen, engine_move)
    return MoveResponse(
        fen=engine_fen,
        engine_move=engine_move,
        engine_fen=engine_fen,
        game_over=board_service.is_game_over(engine_fen),
        outcome=board_service.outcome(engine_fen),
    )


class AnalyseRequest(BaseModel):
    fen: str = chess.STARTING_FEN
    depth: int = Field(default=13, ge=1, le=20)
    multipv: int = Field(default=3, ge=1, le=5)


@app.post("/api/analyse")
def analyse(req: AnalyseRequest) -> dict:
    _validate_fen(req.fen)
    try:
        lines = engine.analyse(req.fen, depth=req.depth, multipv=req.multipv)
    except EngineUnavailableError as exc:
        return {"ok": False, "error": str(exc), "lines": []}
    return {
        "ok": True,
        "lines": [
            {
                "multipv": line.multipv,
                "best_move": line.best_move,
                "pv": line.pv,
                "score_cp": line.score_cp,
                "mate": line.mate,
            }
            for line in lines
        ],
    }


app.mount(
    "/static", StaticFiles(directory=str(STATIC_DIR)), name="static"
)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))
