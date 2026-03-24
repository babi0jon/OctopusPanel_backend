from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from arq.connections import ArqRedis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.posting_support import build_validation_error_response, build_validation_response
from app.database import get_db_session
from app.dependencies import get_arq_pool
from app.queries.jobs import create_job_log
from app.schemas.common import ErrorResponse
from app.schemas.g2g import (
    CleanupRequest,
    G2GCookieLoadRequest,
    G2GCookieLoadResponse,
    G2GConfiguredProfileOut,
    PostRequest,
)
from app.schemas.jobs import JobEnqueuedResponse, JobType
from app.schemas.posting import PostingValidationResponse
from app.services.g2g.session_manager.cookie_loader import load_cookies_for_profile
from app.services.g2g.session_manager.profile_info import load_profile_infos
from app.services.posting import build_posting_validation
from app.shared_types import G2G_MARKETPLACE
from utils.logger import get_logger


router = APIRouter()
logger = get_logger(__name__)


@router.post(
    "/cleanup",
    response_model=JobEnqueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Enqueue G2G cleanup job",
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
async def start_cleanup(
    request: CleanupRequest,
    arq_pool: ArqRedis = Depends(get_arq_pool),
    db: AsyncSession = Depends(get_db_session),
) -> JobEnqueuedResponse:
    logger.info(
        "G2G cleanup enqueue requested: profile_id=%s delete_all=%s",
        request.profile_id,
        request.delete_all,
    )
    configured_profiles = await asyncio.to_thread(load_profile_infos)
    configured_profile_ids = [profile.seller_id for profile in configured_profiles]
    if request.profile_id is None and not configured_profile_ids:
        raise HTTPException(
            status_code=400,
            detail="No G2G profiles are configured for cleanup. Add entries to data/profile-info.txt or pass profile_id explicitly.",
        )
    if request.profile_id is not None and request.profile_id not in configured_profile_ids:
        raise HTTPException(
            status_code=404,
            detail=f"G2G profile_id '{request.profile_id}' is not configured in data/profile-info.txt.",
        )

    job = await arq_pool.enqueue_job(
        "run_g2g_cleanup",
        profile_id=request.profile_id,
        delete_all=request.delete_all,
    )
    if job is None:
        raise HTTPException(status_code=500, detail="Failed to enqueue G2G cleanup job")

    await create_job_log(db, job_id=job.job_id, job_type="g2g_cleanup")
    logger.info(
        "G2G cleanup job enqueued: job_id=%s profile_id=%s delete_all=%s",
        job.job_id,
        request.profile_id,
        request.delete_all,
    )
    return JobEnqueuedResponse(
        job_id=job.job_id,
        job_type=JobType.g2g_cleanup,
        message="G2G cleanup job enqueued",
    )


@router.post(
    "/post/validate",
    response_model=PostingValidationResponse,
    summary="Validate G2G posting batch",
    responses={400: {"model": ErrorResponse}},
)
async def validate_post(
    request: PostRequest,
    db: AsyncSession = Depends(get_db_session),
) -> PostingValidationResponse:
    try:
        validation = await build_posting_validation(
            db,
            parse_run_id=request.parse_run_id,
            marketplace=G2G_MARKETPLACE,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return build_validation_response(validation)


@router.post(
    "/post",
    response_model=JobEnqueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Enqueue G2G posting job",
    responses={400: {"model": PostingValidationResponse}, 404: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
async def start_post(
    request: PostRequest,
    arq_pool: ArqRedis = Depends(get_arq_pool),
    db: AsyncSession = Depends(get_db_session),
) -> JobEnqueuedResponse | JSONResponse:
    logger.info(
        "G2G post enqueue requested: parse_run_id=%s",
        request.parse_run_id,
    )
    try:
        validation = await build_posting_validation(
            db,
            parse_run_id=request.parse_run_id,
            marketplace=G2G_MARKETPLACE,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not validation.ready_to_post:
        return build_validation_error_response(validation)

    job = await arq_pool.enqueue_job(
        "run_g2g_post",
        parse_run_id=request.parse_run_id,
    )
    if job is None:
        raise HTTPException(status_code=500, detail="Failed to enqueue G2G posting job")

    await create_job_log(db, job_id=job.job_id, job_type="g2g_post")
    logger.info(
        "G2G post job enqueued: job_id=%s parse_run_id=%s",
        job.job_id,
        request.parse_run_id,
    )
    return JobEnqueuedResponse(
        job_id=job.job_id,
        job_type=JobType.g2g_post,
        message="G2G posting job enqueued",
    )


@router.post(
    "/cookies/load",
    response_model=G2GCookieLoadResponse,
    summary="Load G2G cookies for a profile",
    responses={400: {"model": ErrorResponse}},
)
async def load_cookies(request: G2GCookieLoadRequest) -> G2GCookieLoadResponse:
    logger.info(
        "G2G cookie load requested: username=%s profile_id=%s proxy=%s status=%s cookies=%s",
        request.username,
        request.profile_id,
        request.proxy,
        request.status,
        request.cookies,
    )
    try:
        result = await asyncio.to_thread(
            load_cookies_for_profile,
            username=request.username,
            g2g_id=request.profile_id,
            cookies=request.cookies,
            proxy_raw=request.proxy or "",
            status=request.status,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        cookie_path = str(result.cookie_path.relative_to(Path.cwd()))
    except ValueError:
        cookie_path = str(result.cookie_path)

    logger.info(
        "G2G cookie load completed: username=%s profile_id=%s proxy=%s status=%s cookie_path=%s created_profile=%s",
        result.username,
        result.g2g_id,
        request.proxy,
        result.status,
        cookie_path,
        result.created_profile,
    )

    return G2GCookieLoadResponse(
        username=result.username,
        profile_id=result.g2g_id,
        status=result.status,
        has_proxy=result.has_proxy,
        cookie_path=cookie_path,
        created_profile=result.created_profile,
    )


@router.get(
    "/configured-profiles",
    response_model=list[G2GConfiguredProfileOut],
    summary="List configured G2G profiles",
)
async def list_configured_profiles() -> list[G2GConfiguredProfileOut]:
    configured_profiles = await asyncio.to_thread(load_profile_infos)
    return [
        G2GConfiguredProfileOut(
            username=profile.username or profile.seller_id,
            profile_id=profile.seller_id,
            proxy=profile.proxy_raw,
            status=profile.status,
            has_proxy=bool(profile.proxy_raw),
        )
        for profile in configured_profiles
    ]
