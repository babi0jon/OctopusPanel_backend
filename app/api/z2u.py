import asyncio
from datetime import datetime
from pathlib import Path
from typing import cast

from arq.connections import ArqRedis
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.posting_support import build_validation_error_response, build_validation_response
from app.database import get_db_session
from app.dependencies import get_arq_pool
from app.queries.jobs import create_job_log
from app.queries.z2u_cleanup_settings import (
    DEFAULT_INTERVAL_SEC,
    disable_z2u_cleanup_settings,
    get_z2u_cleanup_settings,
    upsert_z2u_cleanup_settings,
)
from app.schemas.common import ErrorResponse
from app.schemas.jobs import JobEnqueuedResponse, JobType
from app.schemas.posting import PostingValidationResponse
from app.schemas.z2u import (
    Z2UCleanupRequest,
    Z2UCleanupSettingsOut,
    Z2UCookieLoadRequest,
    Z2UCookieLoadResponse,
    Z2UConfiguredProfileOut,
    Z2UPostRequest,
)
from app.services.posting import build_posting_validation
from app.services.z2u.session_manager.cookie_loader import load_cookies_for_profile
from app.services.z2u.session_manager.monitor import build_z2u_monitor_status_rows
from app.services.z2u.session_manager.profile_info import load_profile_infos
from app.shared_types import Z2U_MARKETPLACE
from utils.logger import get_logger


router = APIRouter()
logger = get_logger(__name__)


def _build_cleanup_settings_payload(settings) -> Z2UCleanupSettingsOut:
    if settings is None:
        return Z2UCleanupSettingsOut(
            enabled=False,
            interval_sec=DEFAULT_INTERVAL_SEC,
            last_job_id=None,
            next_run_at=None,
        )

    return Z2UCleanupSettingsOut(
        enabled=bool(settings.enabled),
        interval_sec=int(settings.interval_sec),
        last_job_id=str(settings.last_job_id).strip() if settings.last_job_id else None,
        next_run_at=settings.next_run_at,
    )


@router.post(
    "/cleanup",
    response_model=JobEnqueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Enqueue Z2U cleanup job",
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
async def start_cleanup(
    request: Z2UCleanupRequest,
    arq_pool: ArqRedis = Depends(get_arq_pool),
    db: AsyncSession = Depends(get_db_session),
) -> JobEnqueuedResponse:
    logger.info(
        "Z2U cleanup enqueue requested: username=%s delete_all=%s interval_sec=%s",
        request.username,
        request.delete_all,
        request.interval_sec,
    )
    configured_profiles = await asyncio.to_thread(load_profile_infos)
    configured_usernames = [profile.username for profile in configured_profiles]
    if request.username is None and not configured_usernames:
        raise HTTPException(
            status_code=400,
            detail="No Z2U usernames are configured for cleanup. Add entries to data/profile-info.txt or pass username explicitly.",
        )
    if request.username is not None and request.username not in configured_usernames:
        raise HTTPException(
            status_code=404,
            detail=f"Z2U username '{request.username}' is not configured in data/profile-info.txt.",
        )
    if not request.delete_all and request.username is not None:
        raise HTTPException(
            status_code=400,
            detail="Recurring Z2U cleanup runs all configured usernames together. Omit username when delete_all is false.",
        )

    job = await arq_pool.enqueue_job(
        "run_z2u_cleanup",
        username=request.username,
        delete_all=request.delete_all,
    )
    if job is None:
        raise HTTPException(status_code=500, detail="Failed to enqueue Z2U cleanup job")

    await create_job_log(db, job_id=job.job_id, job_type="z2u_cleanup")
    if not request.delete_all:
        await upsert_z2u_cleanup_settings(
            db,
            enabled=True,
            interval_sec=request.interval_sec,
            last_job_id=job.job_id,
            next_run_at=None,
        )
    logger.info(
        "Z2U cleanup job enqueued: job_id=%s username=%s delete_all=%s interval_sec=%s",
        job.job_id,
        request.username,
        request.delete_all,
        request.interval_sec,
    )
    return JobEnqueuedResponse(
        job_id=job.job_id,
        job_type=JobType.z2u_cleanup,
        message=(
            "Z2U cleanup job enqueued"
            if request.delete_all
            else "Z2U cleanup job enqueued and hourly cleanup enabled"
        ),
    )


@router.get(
    "/cleanup/settings",
    response_model=Z2UCleanupSettingsOut,
    summary="Get Z2U cleanup schedule settings",
)
async def get_cleanup_settings(
    db: AsyncSession = Depends(get_db_session),
) -> Z2UCleanupSettingsOut:
    settings = await get_z2u_cleanup_settings(db)
    return _build_cleanup_settings_payload(settings)


@router.post(
    "/cleanup/stop",
    response_model=Z2UCleanupSettingsOut,
    summary="Disable recurring Z2U cleanup",
)
async def stop_cleanup(
    db: AsyncSession = Depends(get_db_session),
) -> Z2UCleanupSettingsOut:
    settings = await disable_z2u_cleanup_settings(db)
    logger.info("Recurring Z2U cleanup disabled")
    return _build_cleanup_settings_payload(settings)


@router.post(
    "/post/validate",
    response_model=PostingValidationResponse,
    summary="Validate Z2U posting batch",
    responses={400: {"model": ErrorResponse}},
)
async def validate_post(
    request: Z2UPostRequest,
    db: AsyncSession = Depends(get_db_session),
) -> PostingValidationResponse:
    try:
        validation = await build_posting_validation(
            db,
            parse_run_id=request.parse_run_id,
            marketplace=Z2U_MARKETPLACE,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return build_validation_response(validation)


@router.post(
    "/post",
    response_model=JobEnqueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Enqueue Z2U posting job",
    responses={400: {"model": PostingValidationResponse}, 404: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
async def start_post(
    request: Z2UPostRequest,
    arq_pool: ArqRedis = Depends(get_arq_pool),
    db: AsyncSession = Depends(get_db_session),
) -> JobEnqueuedResponse | JSONResponse:
    logger.info(
        "Z2U post enqueue requested: parse_run_id=%s",
        request.parse_run_id,
    )
    try:
        validation = await build_posting_validation(
            db,
            parse_run_id=request.parse_run_id,
            marketplace=Z2U_MARKETPLACE,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not validation.ready_to_post:
        return build_validation_error_response(validation)

    job = await arq_pool.enqueue_job(
        "run_z2u_post",
        parse_run_id=request.parse_run_id,
    )
    if job is None:
        raise HTTPException(status_code=500, detail="Failed to enqueue Z2U posting job")

    await create_job_log(db, job_id=job.job_id, job_type="z2u_post")
    logger.info(
        "Z2U post job enqueued: job_id=%s parse_run_id=%s",
        job.job_id,
        request.parse_run_id,
    )
    return JobEnqueuedResponse(
        job_id=job.job_id,
        job_type=JobType.z2u_post,
        message="Z2U posting job enqueued",
    )


@router.post(
    "/cookies/load",
    response_model=Z2UCookieLoadResponse,
    summary="Load Z2U cookies for a username",
    responses={400: {"model": ErrorResponse}},
)
async def load_cookies(request: Z2UCookieLoadRequest) -> Z2UCookieLoadResponse:
    logger.info(
        "Z2U cookie load requested: username=%s status=%s cookies=%s",
        request.username,
        request.status,
        request.cookies,
    )
    try:
        result = await asyncio.to_thread(
            load_cookies_for_profile,
            username=request.username,
            cookies=request.cookies,
            status=request.status,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        cookie_path = str(result.cookie_path.relative_to(Path.cwd()))
    except ValueError:
        cookie_path = str(result.cookie_path)

    logger.info(
        "Z2U cookie load completed: username=%s status=%s cookie_path=%s created_profile=%s",
        result.username,
        result.status,
        cookie_path,
        result.created_profile,
    )

    return Z2UCookieLoadResponse(
        username=result.username,
        status=result.status,
        cookie_path=cookie_path,
        created_profile=result.created_profile,
    )


@router.get(
    "/configured-profiles",
    response_model=list[Z2UConfiguredProfileOut],
    summary="List configured Z2U usernames",
)
async def list_configured_profiles() -> list[Z2UConfiguredProfileOut]:
    configured_profiles = await asyncio.to_thread(load_profile_infos)
    return [
        Z2UConfiguredProfileOut(
            username=str(profile_row["username"]),
            status=str(profile_row["status"]),
            has_cookie_file=bool(profile_row["has_cookie_file"]),
            session_alive=cast(bool | None, profile_row["session_alive"]),
            last_check_at=cast(datetime | None, profile_row["last_check_at"]),
            last_ok_at=cast(datetime | None, profile_row["last_ok_at"]),
            last_error=cast(str | None, profile_row["last_error"]),
        )
        for profile_row in build_z2u_monitor_status_rows(configured_profiles)
    ]
