"""Stockfish over UCI, via python-chess.

One engine process, opened once and reused. Never one process per request.
A Stockfish process left running eats server RAM, so quit() is always in
a finally / close path.
"""

import threading
from dataclasses import dataclass

import chess
import chess.engine

from app.core.config import settings
from app.engine.eval_cache import EvalCache


class EngineUnavailableError(RuntimeError):
    """Stockfish is not installed or failed to start."""


@dataclass
class EngineLine:
    multipv: int
    best_move: str
    pv: list[str]
    score_cp: int | None = None  # centipawns, White's point of view
    mate: int | None = None  # moves to mate, + = White mates, - = Black mates


def elo_to_skill_level(elo: int) -> int:
    """Map a human Elo 800-1900 to Stockfish Skill Level 0-20, linearly.

    Pre-flight ruling for sparring. This is Stockfish limited by level,
    labelled as such in the UI — it is not Maia 3.
    """
    clamped = max(800, min(1900, elo))
    return round((clamped - 800) / (1900 - 800) * 20)


class StockfishEngine:
    def __init__(
        self,
        path: str | None = None,
        cache: EvalCache | None = None,
    ):
        self._path = path or settings.stockfish_path
        self._cache = cache or EvalCache()
        self._engine: chess.engine.SimpleEngine | None = None
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        try:
            self._open()
            return True
        except EngineUnavailableError:
            return False

    def _open(self) -> chess.engine.SimpleEngine:
        if self._engine is None:
            try:
                self._engine = chess.engine.SimpleEngine.popen_uci(self._path)
            except Exception as exc:
                raise EngineUnavailableError(
                    f"could not start Stockfish at {self._path!r}: {exc}"
                ) from exc
            self._engine.configure(
                {"Threads": settings.engine_threads, "Hash": settings.engine_hash_mb}
            )
        return self._engine

    def close(self) -> None:
        engine, self._engine = self._engine, None
        if engine is not None:
            try:
                engine.quit()
            except Exception:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def analyse(
        self, fen: str, depth: int | None = None, multipv: int | None = None
    ) -> list[EngineLine]:
        depth = depth or settings.default_depth
        multipv = multipv or settings.default_multipv
        cached = self._cache.get(fen, depth, multipv)
        if cached is not None:
            return [EngineLine(**line) for line in cached]
        with self._lock:
            engine = self._open()
            # Full strength: a sparring game may have left Skill Level low
            # on this shared process; analysis must never inherit it.
            engine.configure({"Skill Level": 20, "UCI_LimitStrength": False})
            # Build the board outside the try: a malformed FEN is a
            # caller error (ValueError), not an engine failure.
            board = chess.Board(fen)
            try:
                infos = engine.analyse(
                    board, chess.engine.Limit(depth=depth), multipv=multipv
                )
            except Exception as exc:
                raise EngineUnavailableError(f"Stockfish analysis failed: {exc}") from exc
        lines = [self._to_line(info) for info in infos]
        self._cache.put(
            fen, depth, multipv, [line.__dict__ for line in lines]
        )
        return lines

    def play_move(self, fen: str, elo: int = 840) -> str:
        """Best move for a Stockfish limited to the given human Elo.

        Returns the move in UCI. Raises EngineUnavailableError if no engine.
        """
        skill = elo_to_skill_level(elo)
        elo = max(800, min(1900, elo))
        with self._lock:
            engine = self._open()
            try:
                # UCI_Elo only accepts 1320-3190 in Stockfish 17.1; below
                # that, Skill Level alone limits the engine.
                if elo >= 1320:
                    engine.configure(
                        {"Skill Level": skill, "UCI_LimitStrength": True,
                         "UCI_Elo": elo}
                    )
                else:
                    engine.configure(
                        {"Skill Level": skill, "UCI_LimitStrength": False}
                    )
                board = chess.Board(fen)
                result = engine.play(board, chess.engine.Limit(depth=13))
            except Exception as exc:
                raise EngineUnavailableError(f"Stockfish play failed: {exc}") from exc
            finally:
                try:
                    # Leave the shared engine at full strength so the
                    # next analyse() never inherits the sparring level.
                    engine.configure(
                        {"Skill Level": 20, "UCI_LimitStrength": False}
                    )
                except Exception:
                    pass
        if result.move is None:
            raise EngineUnavailableError("Stockfish returned no move")
        return result.move.uci()

    @staticmethod
    def _to_line(info: dict) -> EngineLine:
        score = info["score"].white()
        pv = [move.uci() for move in info.get("pv", [])]
        return EngineLine(
            multipv=info.get("multipv", 1),
            best_move=pv[0] if pv else "",
            pv=pv,
            score_cp=None if score.is_mate() else score.score(),
            mate=score.mate() if score.is_mate() else None,
        )
