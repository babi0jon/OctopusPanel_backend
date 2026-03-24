from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


DEFAULT_PARSE_SOURCES_DATABASE_URL = "sqlite+aiosqlite:///./data/parse_sources.db"
PARSE_SOURCES_DATABASE_URL = os.getenv(
    "PARSE_SOURCES_DATABASE_URL",
    DEFAULT_PARSE_SOURCES_DATABASE_URL,
)


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    parsed = urlparse(database_url)
    if parsed.scheme != "sqlite+aiosqlite":
        return

    raw_path = parsed.path.lstrip("/")
    if not raw_path:
        return

    Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


_ensure_sqlite_parent_dir(PARSE_SOURCES_DATABASE_URL)

engine = create_async_engine(
    PARSE_SOURCES_DATABASE_URL,
    echo=False,
)

async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class SourcesBase(DeclarativeBase):
    pass


async def create_parse_sources_tables() -> None:
    import app.sources_models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(SourcesBase.metadata.create_all)
