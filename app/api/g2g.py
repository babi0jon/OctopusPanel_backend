from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from arq.connections import ArqRedis
from arq.jobs import Job as ArqJob
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.posting_support import build_validation_error_response, build_validation_response
from app.database import get_db_session
from app.dependencies import get_arq_pool
from app.queries.jobs import (
    build_cleanup_job_metadata,
    build_post_job_metadata,
    create_job_log,
    find_latest_active_job_log,
)
from app.schemas.common import ErrorResponse
from app.schemas.g2g import (
    CleanupRequest,
    G2GCookieLoadRequest,
    G2GCookieLoadResponse,
    G2GConfiguredProfileOut,
    G2GProfileUpdateRequest,
    PostRequest,
)
from app.schemas.jobs import JobEnqueuedResponse, JobType
from app.schemas.posting import PostingValidationResponse
from app.services.g2g.session_manager.cookie_loader import load_cookies_for_profile, update_existing_profile
from app.services.g2g.session_manager.profile_info import get_profile_info, load_profile_infos
from app.services.posting import build_posting_validation
from utils.logger import get_logger


router = APIRouter()
logger = get_logger(__name__)


async def _find_existing_active_job_id(
    *,
    db: AsyncSession,
    arq_pool: ArqRedis,
    job_type: str,
    metadata: dict[str, object],
) -> str | None:
    job_log = await find_latest_active_job_log(
        db,
        job_type=job_type,
        metadata_filters=metadata,
    )
    if job_log is None:
        return None

    job_status = await ArqJob(job_log.job_id, redis=arq_pool).status()
    status_text = job_status.value if hasattr(job_status, "value") else str(job_status)
    if status_text == "not_found":
        return None

    return job_log.job_id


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
        "G2G cleanup enqueue requested: profile_id=%s delete_all=%s monitor=%s",
        request.profile_id,
        request.delete_all,
        request.monitor,
    )
    if request.delete_all and request.monitor:
        raise HTTPException(
            status_code=400,
            detail="Monitoring cannot be combined with full account cleanup.",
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

    metadata = build_cleanup_job_metadata(
        profile_id=request.profile_id,
        delete_all=request.delete_all,
        monitor=request.monitor,
    )
    existing_job_id = await _find_existing_active_job_id(
        db=db,
        arq_pool=arq_pool,
        job_type="g2g_cleanup",
        metadata=metadata,
    )
    if existing_job_id is not None:
        logger.info(
            "Reusing active G2G cleanup job: job_id=%s profile_id=%s delete_all=%s monitor=%s",
            existing_job_id,
            request.profile_id,
            request.delete_all,
            request.monitor,
        )
        return JobEnqueuedResponse(
            job_id=existing_job_id,
            job_type=JobType.g2g_cleanup,
            message="G2G cleanup job already active",
        )

    job = await arq_pool.enqueue_job(
        "run_g2g_cleanup",
        profile_id=request.profile_id,
        delete_all=request.delete_all,
        monitor=request.monitor,
    )
    if job is None:
        raise HTTPException(status_code=500, detail="Failed to enqueue G2G cleanup job")

    await create_job_log(
        db,
        job_id=job.job_id,
        job_type="g2g_cleanup",
        metadata=metadata,
    )
    logger.info(
        "G2G cleanup job enqueued: job_id=%s profile_id=%s delete_all=%s monitor=%s",
        job.job_id,
        request.profile_id,
        request.delete_all,
        request.monitor,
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
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not validation.ready_to_post:
        return build_validation_error_response(validation)

    metadata = build_post_job_metadata(parse_run_id=request.parse_run_id)
    existing_job_id = await _find_existing_active_job_id(
        db=db,
        arq_pool=arq_pool,
        job_type="g2g_post",
        metadata=metadata,
    )
    if existing_job_id is not None:
        logger.info(
            "Reusing active G2G post job: job_id=%s parse_run_id=%s",
            existing_job_id,
            request.parse_run_id,
        )
        return JobEnqueuedResponse(
            job_id=existing_job_id,
            job_type=JobType.g2g_post,
            message="G2G posting job already active",
        )

    job = await arq_pool.enqueue_job(
        "run_g2g_post",
        parse_run_id=request.parse_run_id,
    )
    if job is None:
        raise HTTPException(status_code=500, detail="Failed to enqueue G2G posting job")

    await create_job_log(
        db,
        job_id=job.job_id,
        job_type="g2g_post",
        metadata=metadata,
    )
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

    return G2GCookieLoadResponse(
        username=result.username,
        profile_id=result.g2g_id,
        status=result.status,
        has_proxy=result.has_proxy,
        cookie_path=cookie_path,
        created_profile=result.created_profile,
    )


@router.post(
    "/updateprofile",
    response_model=G2GConfiguredProfileOut,
    summary="Update proxy and/or cookies for an existing G2G profile",
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def update_profile(request: G2GProfileUpdateRequest) -> G2GConfiguredProfileOut:
    if request.proxy is None and not request.cookies:
        raise HTTPException(status_code=400, detail="Provide proxy or cookies")

    try:
        profile = await asyncio.to_thread(get_profile_info, request.profile_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        result = await asyncio.to_thread(
            update_existing_profile,
            profile=profile,
            proxy_raw=request.proxy,
            cookies=request.cookies,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return G2GConfiguredProfileOut(
        username=result.username,
        profile_id=result.g2g_id,
        proxy=request.proxy if request.proxy is not None else profile.proxy_raw,
        status=result.status,
        has_proxy=result.has_proxy,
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
