from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_parse_sources_database_url, load_root_env
from app.paths import ensure_sqlite_parent_dir

load_root_env()
PARSE_SOURCES_DATABASE_URL = get_parse_sources_database_url()
ensure_sqlite_parent_dir(PARSE_SOURCES_DATABASE_URL, env_name="PARSE_SOURCES_DATABASE_URL")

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
