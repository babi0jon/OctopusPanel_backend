from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.models import JobStatus
from app.queries.jobs import set_job_status as _set_job_status

if TYPE_CHECKING:
    from app.models import JobLog


async def get_job_log(job_id: str) -> "JobLog | None":
    from app.database import async_session_maker
    from app.queries.jobs import get_job_log as _get_job_log

    async with async_session_maker() as session:
        return await _get_job_log(session, job_id)


async def set_job_status(
    *,
    job_id: str,
    job_type: str,
    status: JobStatus,
    result: dict[str, Any] | None = None,
) -> None:
    await _set_job_status(job_id=job_id, job_type=job_type, status=status, result=result)


def get_cleanup_job_status(result: dict[str, Any]) -> JobStatus:
    profiles_processed = int(result.get("profiles_processed", 0) or 0)
    profiles_failed = int(result.get("profiles_failed", 0) or 0)
    if profiles_processed == 0 and profiles_failed > 0:
        return JobStatus.failed
    return JobStatus.complete


def build_cleanup_failure_result(result: dict[str, Any], fallback_error: str) -> dict[str, Any]:
    error_text = "; ".join(result.get("errors", [])) or fallback_error
    return {"error": error_text, **result}
