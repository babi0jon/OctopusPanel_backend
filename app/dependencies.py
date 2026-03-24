from __future__ import annotations

from arq.connections import ArqRedis
from fastapi import Request

from app.config import AppSettings, get_settings as _get_settings
from app.database import AsyncSession, get_db_session  # noqa: F401


def get_arq_pool(request: Request) -> ArqRedis:
    """Dependency to retrieve the ARQ Redis connection pool from app state."""
    pool = getattr(request.app.state, "arq_pool", None)
    if pool is None:
        raise RuntimeError("ARQ pool is not initialized on app state.")
    return pool


def get_settings() -> AppSettings:
    return _get_settings()
