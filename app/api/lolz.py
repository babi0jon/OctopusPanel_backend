"""POST /lolz/parse — enqueue a LOLZ parse job."""
from __future__ import annotations

from typing import Sequence

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from arq.connections import ArqRedis

from app.database import get_db_session
from app.dependencies import get_arq_pool
from app.models import ParseRun
from app.queries.jobs import create_job_log
from app.queries.parse_sources import count_enabled_parse_sources
from app.queries.parse_runs import list_recent_parse_runs
from app.schemas.common import ErrorResponse
from app.schemas.jobs import JobEnqueuedResponse, JobType
from app.schemas.lolz import LolzParseRequest, ParseRunOut
from utils.logger import get_logger

router = APIRouter()
logger = get_logger(__name__)


@router.post(
    "/parse",
    response_model=JobEnqueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Enqueue LOLZ parse job",
    responses={
        400: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
async def start_parse(
    request: LolzParseRequest = Body(
        ...,
        openapi_examples={
            "basic": {
                "summary": "Limit accepted accounts per link",
                "value": {"max_accounts_per_link": 5},
            }
        },
    ),
    arq_pool: ArqRedis = Depends(get_arq_pool),
    db: AsyncSession = Depends(get_db_session),
) -> JobEnqueuedResponse:
    """Enqueue a LOLZ parse job using enabled parse sources from persistent storage."""
    enabled_source_count = await count_enabled_parse_sources(
        selected_categories=request.selected_categories,
    )
    if enabled_source_count < 1:
        raise HTTPException(status_code=400, detail="No enabled parse sources configured")

    logger.info(
        "LOLZ parse enqueue requested: enabled_sources=%s max_accounts_per_link=%s",
        enabled_source_count,
        request.max_accounts_per_link,
    )

    job = await arq_pool.enqueue_job(
        "run_lolz_parse",
        max_accounts_per_link=request.max_accounts_per_link,
        selected_categories=request.selected_categories,
    )
    if job is None:
        raise HTTPException(status_code=500, detail="Failed to enqueue LOLZ parse job")

    await create_job_log(db, job_id=job.job_id, job_type="lolz_parse")
    logger.info(
        "LOLZ parse job enqueued: job_id=%s enabled_sources=%s",
        job.job_id,
        enabled_source_count,
    )
    return JobEnqueuedResponse(
        job_id=job.job_id,
        job_type=JobType.lolz_parse,
        message="LOLZ parse job enqueued",
    )


@router.get("/parse-runs", response_model=list[ParseRunOut], summary="List recent parse runs")
async def list_parse_runs(
    db: AsyncSession = Depends(get_db_session),
    limit: int = Query(20, ge=1, le=100, description="Maximum number of recent parse runs to return."),
) -> Sequence[ParseRun]:
    """Return the most recent parse runs."""
    return await list_recent_parse_runs(db, limit=limit)
