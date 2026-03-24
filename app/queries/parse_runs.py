from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_maker
from app.models import ParseRun


async def create_parse_run(*, links_file_content: str) -> int:
    async with async_session_maker() as session:
        parse_run = ParseRun(
            total_items=0,
            new_items=0,
            links_file_content=links_file_content,
        )
        session.add(parse_run)
        await session.commit()
        await session.refresh(parse_run)
        return int(parse_run.id)


async def finish_parse_run(*, parse_run_id: int, total_items: int, new_items: int) -> None:
    async with async_session_maker() as session:
        parse_run = await session.get(ParseRun, parse_run_id)
        if parse_run is None:
            return
        parse_run.total_items = total_items
        parse_run.new_items = new_items
        parse_run.finished_at = datetime.now(UTC).replace(tzinfo=None)
        await session.commit()


async def touch_parse_run_finished(*, parse_run_id: int) -> None:
    async with async_session_maker() as session:
        parse_run = await session.get(ParseRun, parse_run_id)
        if parse_run is None:
            return
        parse_run.finished_at = datetime.now(UTC).replace(tzinfo=None)
        await session.commit()
async def list_recent_parse_runs(db: AsyncSession, *, limit: int) -> list[ParseRun]:
    statement = select(ParseRun).order_by(ParseRun.started_at.desc()).limit(limit)
    return list((await db.execute(statement)).scalars().all())
