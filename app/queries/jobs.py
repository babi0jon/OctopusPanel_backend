from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_maker
from app.models import JobLog, JobStatus


async def create_job_log(
    db: AsyncSession,
    *,
    job_id: str,
    job_type: str,
) -> None:
    db.add(JobLog(job_id=job_id, job_type=job_type, status=JobStatus.queued))
    await db.commit()


async def get_job_log(db: AsyncSession, job_id: str) -> JobLog | None:
    statement = select(JobLog).where(JobLog.job_id == job_id)
    return (await db.execute(statement)).scalar_one_or_none()


async def set_job_status(
    *,
    job_id: str,
    job_type: str,
    status: JobStatus,
    result: dict[str, Any] | None = None,
) -> None:
    async with async_session_maker() as session:
        statement = select(JobLog).where(JobLog.job_id == job_id)
        job_log = (await session.execute(statement)).scalar_one_or_none()
        if job_log is None:
            job_log = JobLog(job_id=job_id, job_type=job_type, status=status)
            session.add(job_log)
        else:
            job_log.job_type = job_type
            job_log.status = status

        if status in {JobStatus.complete, JobStatus.failed}:
            job_log.finished_at = datetime.now(UTC).replace(tzinfo=None)
        if result is not None:
            job_log.result_json = json.dumps(result, ensure_ascii=False)

        await session.commit()
