from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_maker
from app.models import JobLog, JobStatus

ACTIVE_JOB_STATUSES = (JobStatus.queued, JobStatus.in_progress)


def build_cleanup_job_metadata(
    *,
    profile_id: str | None,
    delete_all: bool,
    monitor: bool,
) -> dict[str, Any]:
    return {
        "profile_id": profile_id,
        "delete_all": delete_all,
        "monitor": monitor,
    }


def build_post_job_metadata(*, parse_run_id: int) -> dict[str, Any]:
    return {"parse_run_id": parse_run_id}


def load_job_metadata(job_log: JobLog) -> dict[str, Any]:
    raw_value = job_log.result_json
    if raw_value is None:
        return {}

    try:
        decoded = json.loads(raw_value)
    except json.JSONDecodeError:
        return {}

    return decoded if isinstance(decoded, dict) else {}


def _metadata_matches(payload: Mapping[str, Any], filters: Mapping[str, Any]) -> bool:
    for key, value in filters.items():
        if payload.get(key) != value:
            return False
    return True


async def create_job_log(
    db: AsyncSession,
    *,
    job_id: str,
    job_type: str,
    metadata: Mapping[str, Any] | None = None,
) -> None:
    serialized_metadata = json.dumps(dict(metadata), ensure_ascii=False) if metadata else None
    db.add(
        JobLog(
            job_id=job_id,
            job_type=job_type,
            status=JobStatus.queued,
            result_json=serialized_metadata,
        )
    )
    await db.commit()


async def get_job_log(db: AsyncSession, job_id: str) -> JobLog | None:
    statement = select(JobLog).where(JobLog.job_id == job_id)
    return (await db.execute(statement)).scalar_one_or_none()


async def find_latest_active_job_log(
    db: AsyncSession,
    *,
    job_type: str,
    metadata_filters: Mapping[str, Any] | None = None,
) -> JobLog | None:
    statement = (
        select(JobLog)
        .where(
            JobLog.job_type == job_type,
            JobLog.status.in_(ACTIVE_JOB_STATUSES),
        )
        .order_by(JobLog.id.desc())
    )
    job_logs = (await db.execute(statement)).scalars().all()
    filters = dict(metadata_filters or {})

    for job_log in job_logs:
        if _metadata_matches(load_job_metadata(job_log), filters):
            return job_log

    return None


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


async def clear_job_logs() -> int:
    async with async_session_maker() as session:
        result = await session.execute(delete(JobLog))
        await session.commit()
        return int(result.rowcount or 0)
