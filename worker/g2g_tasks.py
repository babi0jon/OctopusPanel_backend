from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.arq_pool import create_arq_pool_or_fail_fast
from app.config import get_settings
from app.models import JobStatus
from app.queries.listings import apply_posting_outcomes, load_postable_g2g_listings
from app.services.g2g.cleanup_manager.cleanup_manager import run_cleanup_manager_async
from app.services.g2g.poster_manager import post_listings
from utils.logger import get_logger, reset_job_id, set_job_id
from worker.job_utils import build_cleanup_failure_result, get_cleanup_job_status, set_job_status


logger = get_logger(__name__)
MONITOR_INTERVAL = timedelta(hours=1)


async def _enqueue_next_cleanup_monitor_run(*, profile_id: str | None) -> str | None:
    pool = await create_arq_pool_or_fail_fast()
    try:
        job = await pool.enqueue_job(
            "run_g2g_cleanup",
            profile_id=profile_id,
            delete_all=False,
            monitor=True,
            _defer_by=MONITOR_INTERVAL,
        )
    finally:
        await pool.close()

    if job is None:
        return None

    next_run_at = datetime.now(UTC) + MONITOR_INTERVAL
    return next_run_at.isoformat()


async def run_g2g_cleanup(
    ctx: dict[str, Any],
    *,
    profile_id: str | None = None,
    delete_all: bool = False,
    monitor: bool = False,
) -> dict[str, Any]:
    settings = get_settings()
    job_id = str(ctx.get("job_id") or "")
    job_context_token = set_job_id(job_id)

    try:
        if delete_all and monitor:
            raise ValueError("Monitoring cannot be combined with full account cleanup.")

        logger.info(
            "Starting G2G cleanup job: job_id=%s profile_id=%s delete_all=%s monitor=%s",
            job_id,
            profile_id,
            delete_all,
            monitor,
        )
        if job_id:
            await set_job_status(job_id=job_id, job_type="g2g_cleanup", status=JobStatus.in_progress)

        result = await run_cleanup_manager_async(
            profile_id=profile_id,
            lolz_token=settings.lolz_api_token,
            delete_all=delete_all,
        )
        if monitor:
            next_run_at = await _enqueue_next_cleanup_monitor_run(profile_id=profile_id)
            if next_run_at is None:
                raise RuntimeError("Failed to enqueue the next monitor cleanup run.")
            result = {
                **result,
                "next_run_at": next_run_at,
            }
        job_status = get_cleanup_job_status(result)
        if job_id:
            await set_job_status(
                job_id=job_id,
                job_type="g2g_cleanup",
                status=job_status,
                result=(
                    result
                    if job_status == JobStatus.complete
                    else build_cleanup_failure_result(result, "G2G cleanup failed")
                ),
            )
        logger.info(
            "Completed G2G cleanup job: job_id=%s status=%s monitor=%s",
            job_id,
            job_status.value,
            monitor,
        )
        return result
    except Exception as exc:
        if job_id:
            await set_job_status(
                job_id=job_id,
                job_type="g2g_cleanup",
                status=JobStatus.failed,
                result={"error": str(exc)},
            )
        logger.exception(
            "G2G cleanup job failed: job_id=%s profile_id=%s delete_all=%s monitor=%s error=%s",
            job_id,
            profile_id,
            delete_all,
            monitor,
            exc,
        )
        raise
    finally:
        reset_job_id(job_context_token)


async def run_g2g_post(
    ctx: dict[str, Any],
    *,
    parse_run_id: int,
) -> dict[str, Any]:
    job_id = str(ctx.get("job_id") or "")
    job_context_token = set_job_id(job_id)

    try:
        logger.info(
            "Starting G2G post job: job_id=%s parse_run_id=%s",
            job_id,
            parse_run_id,
        )
        if job_id:
            await set_job_status(job_id=job_id, job_type="g2g_post", status=JobStatus.in_progress)

        listings, source_label = await load_postable_g2g_listings(parse_run_id=parse_run_id)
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
                job_type="g2g_post",
                status=JobStatus.complete,
                result=result,
            )
        logger.info(
            "Completed G2G post job: job_id=%s parse_run_id=%s total=%s posted=%s profile_errors=%s posting_errors=%s",
            job_id,
            parse_run_id,
            result.get("total_listings", 0),
            result.get("posted_listings", 0),
            result.get("failed_missing_profile", 0),
            result.get("failed_listings", 0),
        )
        return result
    except Exception as exc:
        if job_id:
            await set_job_status(
                job_id=job_id,
                job_type="g2g_post",
                status=JobStatus.failed,
                result={"error": str(exc), "parse_run_id": parse_run_id},
            )
        logger.exception(
            "G2G post job failed: job_id=%s parse_run_id=%s error=%s",
            job_id,
            parse_run_id,
            exc,
        )
        raise
    finally:
        reset_job_id(job_context_token)
