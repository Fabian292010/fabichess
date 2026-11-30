"""Settings read from the environment. No secrets in code."""

import os


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        raise ValueError(
            f"{name} must be an integer, got {raw!r}"
        ) from None


class Settings:
    stockfish_path: str = os.environ.get("STOCKFISH_PATH", "stockfish")
    database_url: str = os.environ.get(
        "DATABASE_URL", "sqlite:///./fabichess.db"
    )
    eval_cache_max: int = _int_env("EVAL_CACHE_MAX", 400)
    engine_threads: int = _int_env("ENGINE_THREADS", 2)
    engine_hash_mb: int = _int_env("ENGINE_HASH_MB", 256)
    default_depth: int = _int_env("DEFAULT_DEPTH", 13)
    default_multipv: int = _int_env("DEFAULT_MULTIPV", 3)


settings = Settings()
