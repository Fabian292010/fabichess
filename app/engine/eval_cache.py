"""FEN evaluation cache (SQLite). Analyse a position twice, pay once."""

import json
import time

from sqlalchemy import Column, Integer, String, Text

from app.core.database import Base, SessionLocal, engine as db_engine
from app.core.config import settings


class EvalCacheRow(Base):
    __tablename__ = "engine_eval_cache"

    fen = Column(String, primary_key=True)
    depth = Column(Integer, nullable=False)
    multipv = Column(Integer, nullable=False)
    lines_json = Column(Text, nullable=False)
    created_at = Column(Integer, nullable=False, default=lambda: int(time.time()))


class EvalCache:
    """Cache keyed by (fen, depth, multipv), capped at EVAL_CACHE_MAX rows."""

    def __init__(self, session_factory=SessionLocal, max_rows: int | None = None):
        self._sessions = session_factory
        self._max_rows = max_rows if max_rows is not None else settings.eval_cache_max
        Base.metadata.create_all(bind=db_engine)

    def get(self, fen: str, depth: int, multipv: int) -> list[dict] | None:
        with self._sessions() as session:
            row = session.get(EvalCacheRow, fen)
            if row is None or row.depth < depth or row.multipv < multipv:
                return None
            return json.loads(row.lines_json)

    def put(self, fen: str, depth: int, multipv: int, lines: list[dict]) -> None:
        with self._sessions() as session:
            row = session.get(EvalCacheRow, fen)
            payload = json.dumps(lines)
            if row is None:
                row = EvalCacheRow(
                    fen=fen, depth=depth, multipv=multipv,
                    lines_json=payload, created_at=int(time.time()),
                )
                session.add(row)
            else:
                row.depth = depth
                row.multipv = multipv
                row.lines_json = payload
                row.created_at = int(time.time())
            session.commit()
            self._prune(session)

    def _prune(self, session) -> None:
        count = session.query(EvalCacheRow).count()
        if count <= self._max_rows:
            return
        excess = count - self._max_rows
        oldest = (
            session.query(EvalCacheRow)
            .order_by(EvalCacheRow.created_at)
            .limit(excess)
            .all()
        )
        for row in oldest:
            session.delete(row)
        session.commit()
