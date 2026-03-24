"""GET /jobs/{job_id} — poll ARQ job status."""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends
from arq.connections import ArqRedis
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db_session
from app.dependencies import get_arq_pool
from app.queries.jobs import get_job_log
from app.schemas.jobs import (
    G2GCleanupJobResult,
    G2GPostJobResult,
    JobResult,
    JobState,
    JobStatusResponse,
    JobType,
    ParseJobResult,
    Z2UCleanupJobResult,
    Z2UPostJobResult,
)

router = APIRouter()


def _coerce_job_type(value: str | None) -> JobType | None:
    if not value:
        return None
    try:
        return JobType(value)
    except ValueError:
        return None


def _coerce_job_state(value: str) -> JobState:
    normalized = str(value or "").strip().lower()
    if normalized == "deferred":
        normalized = JobState.queued.value
    elif normalized == "expired":
        normalized = JobState.not_found.value

    try:
        return JobState(normalized)
    except ValueError:
        return JobState.not_found


def _load_result_payload(raw_value: str | object | None) -> dict | None:
    if raw_value is None:
        return None
    if isinstance(raw_value, dict):
        return raw_value
    if not isinstance(raw_value, str):
        return None

    try:
        decoded = json.loads(raw_value)
    except json.JSONDecodeError:
        return None

    return decoded if isinstance(decoded, dict) else None


def _parse_result(job_type: JobType | None, payload: dict | None, job_state: JobState) -> JobResult | None:
    if payload is None or job_state != JobState.complete or job_type is None:
        return None

    schema_map = {
        JobType.lolz_parse: ParseJobResult,
        JobType.g2g_post: G2GPostJobResult,
        JobType.g2g_cleanup: G2GCleanupJobResult,
        JobType.z2u_cleanup: Z2UCleanupJobResult,
        JobType.z2u_post: Z2UPostJobResult,
    }
    schema = schema_map.get(job_type)
    if schema is None:
        return None

    try:
        return schema.model_validate(payload)
    except ValidationError:
        return None


def _extract_error(payload: dict | None, job_state: JobState) -> str | None:
    if payload is None or job_state != JobState.failed:
        return None
    error_value = payload.get("error")
    if error_value is None:
        return None
    error_text = str(error_value).strip()
    return error_text or None


@router.get("/{job_id}", response_model=JobStatusResponse, summary="Get async job status")
async def get_job_status(
    job_id: str,
    arq_pool: ArqRedis = Depends(get_arq_pool),
    db: AsyncSession = Depends(get_db_session),
) -> JobStatusResponse:
    """Poll the status of any enqueued job by its job_id."""
    job_log = await get_job_log(db, job_id)
    if job_log is not None:
        job_type = _coerce_job_type(job_log.job_type)
        job_state = _coerce_job_state(job_log.status.value)
        payload = _load_result_payload(job_log.result_json)
        return JobStatusResponse(
            job_id=job_id,
            job_type=job_type,
            status=job_state,
            result=_parse_result(job_type, payload, job_state),
            error=_extract_error(payload, job_state),
            started_at=job_log.started_at,
            finished_at=job_log.finished_at,
        )

    arq_pool_client: Any = arq_pool
    job = await arq_pool_client.job(job_id)
    if job is None:
        return JobStatusResponse(job_id=job_id, status=JobState.not_found)

    raw_status = await job.status()
    status_str = raw_status.value if hasattr(raw_status, "value") else str(raw_status)
    job_state = _coerce_job_state(status_str)

    payload = None
    info = await job.info()
    if info is not None and info.result is not None:
        payload = _load_result_payload(info.result)

    return JobStatusResponse(
        job_id=job_id,
        status=job_state,
        result=None,
        error=_extract_error(payload, job_state),
    )
