from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from arq.connections import ArqRedis

from app.config import get_settings
from app.database import async_session_maker
from app.models import JobStatus
from app.queries.listings import apply_posting_outcomes, load_postable_marketplace_listings
from app.queries.z2u_cleanup_settings import get_z2u_cleanup_settings, upsert_z2u_cleanup_settings
from app.services.z2u.cleanup_manager.cleanup_manager import run_cleanup_manager_async
from app.services.z2u.poster.manager import post_listings
from app.shared_types import Z2U_MARKETPLACE
from utils.logger import get_logger, reset_job_id, set_job_id
from worker.job_utils import build_cleanup_failure_result, get_cleanup_job_status, set_job_status


logger = get_logger(__name__)


async def _schedule_next_recurring_cleanup(ctx: dict[str, Any], *, current_job_id: str) -> None:
    redis = ctx.get("redis")
    if not isinstance(redis, ArqRedis):
        logger.warning("Recurring Z2U cleanup was not rescheduled because worker redis context is missing")
        return

    async with async_session_maker() as session:
        settings = await get_z2u_cleanup_settings(session)
        if settings is None or not settings.enabled:
            logger.info("Recurring Z2U cleanup is disabled; skipping reschedule")
            return

        tracked_job_id = str(settings.last_job_id or "").strip()
        if not current_job_id or tracked_job_id != current_job_id:
            logger.info(
                "Skipping recurring Z2U cleanup reschedule: current_job_id=%s tracked_job_id=%s",
                current_job_id or "-",
                tracked_job_id or "-",
            )
            return

        interval_sec = max(60, int(settings.interval_sec or 3600))
        next_run_at = datetime.now(UTC).replace(tzinfo=None) + timedelta(seconds=interval_sec)
        next_job = await redis.enqueue_job(
            "run_z2u_cleanup",
            username=None,
            delete_all=False,
            _defer_by=interval_sec,
        )
        if next_job is None:
            logger.warning(
                "Failed to enqueue next recurring Z2U cleanup job: current_job_id=%s interval_sec=%s",
                current_job_id or "-",
                interval_sec,
            )
            return

        await upsert_z2u_cleanup_settings(
            session,
            enabled=True,
            interval_sec=interval_sec,
            last_job_id=next_job.job_id,
            next_run_at=next_run_at,
        )
        logger.info(
            "Scheduled next recurring Z2U cleanup job: current_job_id=%s next_job_id=%s next_run_at=%s interval_sec=%s",
            current_job_id or "-",
            next_job.job_id,
            next_run_at,
            interval_sec,
        )


async def run_z2u_post(
    ctx: dict[str, Any],
    *,
    parse_run_id: int,
) -> dict[str, Any]:
    job_id = str(ctx.get("job_id") or "")
    job_context_token = set_job_id(job_id)

    try:
        logger.info(
            "Starting Z2U post job: job_id=%s parse_run_id=%s",
            job_id or "-",
            parse_run_id,
        )
        if job_id:
            await set_job_status(job_id=job_id, job_type="z2u_post", status=JobStatus.in_progress)

        listings, source_label = await load_postable_marketplace_listings(
            marketplace=Z2U_MARKETPLACE,
            parse_run_id=parse_run_id,
        )
        result = await post_listings(
            listings,
            parse_run_id=parse_run_id,
            source_label=source_label,
        )
        raw_outcomes = result.get("listing_outcomes", [])
        listing_outcomes = raw_outcomes if isinstance(raw_outcomes, list) else []
        await apply_posting_outcomes(listing_outcomes)
        if job_id:
            await set_job_status(
                job_id=job_id,
                job_type="z2u_post",
                status=JobStatus.complete,
                result=result,
            )
        logger.info("Completed Z2U post job: job_id=%s result=%s", job_id or "-", result)
        return result
    except Exception as exc:
        if job_id:
            await set_job_status(
                job_id=job_id,
                job_type="z2u_post",
                status=JobStatus.failed,
                result={"error": str(exc), "parse_run_id": parse_run_id},
            )
        logger.exception(
            "Z2U post job failed: job_id=%s parse_run_id=%s error=%s",
            job_id or "-",
            parse_run_id,
            exc,
        )
        raise
    finally:
        reset_job_id(job_context_token)


async def run_z2u_cleanup(
    ctx: dict[str, Any],
    *,
    username: str | None = None,
    delete_all: bool = False,
) -> dict[str, Any]:
    settings = get_settings()
    job_id = str(ctx.get("job_id") or "")
    job_context_token = set_job_id(job_id)

    try:
        logger.info(
            "Starting Z2U cleanup job: job_id=%s username=%s delete_all=%s",
            job_id or "-",
            username,
            delete_all,
        )
        if job_id:
            await set_job_status(job_id=job_id, job_type="z2u_cleanup", status=JobStatus.in_progress)

        result = await run_cleanup_manager_async(
            username=username,
            lolz_token=settings.lolz_api_token,
            delete_all=delete_all,
        )
        job_status = get_cleanup_job_status(result)
        if job_id:
            await set_job_status(
                job_id=job_id,
                job_type="z2u_cleanup",
                status=job_status,
                result=(
                    result
                    if job_status == JobStatus.complete
                    else build_cleanup_failure_result(result, "Z2U cleanup failed")
                ),
            )
        logger.info("Completed Z2U cleanup job: job_id=%s result=%s", job_id or "-", result)
        if not delete_all and username is None:
            await _schedule_next_recurring_cleanup(ctx, current_job_id=job_id)
        return result
    except Exception as exc:
        if job_id:
            await set_job_status(
                job_id=job_id,
                job_type="z2u_cleanup",
                status=JobStatus.failed,
                result={"error": str(exc), "username": username, "delete_all": delete_all},
            )
        logger.exception(
            "Z2U cleanup job failed: job_id=%s username=%s delete_all=%s error=%s",
            job_id or "-",
            username,
            delete_all,
            exc,
        )
        if not delete_all and username is None:
            await _schedule_next_recurring_cleanup(ctx, current_job_id=job_id)
        raise
    finally:
        reset_job_id(job_context_token)
