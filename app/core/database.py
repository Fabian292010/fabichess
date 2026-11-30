"""SQLite engine and session. The database is created, never migrated here."""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import settings

Base = declarative_base()

engine = create_engine(
    settings.database_url, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    # Import models so their tables are registered on Base.
    from app.engine import eval_cache  # noqa: F401
    from app.features.games import models as _game_models  # noqa: F401
    from app.features.plan import models as _plan_models  # noqa: F401
    from app.features.puzzles import models as _puzzle_models  # noqa: F401
    from app.migrations import models as _migration_models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
