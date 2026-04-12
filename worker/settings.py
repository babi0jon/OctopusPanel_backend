from __future__ import annotations

from arq.connections import RedisSettings

from app.arq_pool import build_redis_settings
from app.config import get_settings
from app.database import create_all_tables
from app.paths import DROPBOX_IMAGES_DIR, ensure_runtime_directories
from app.queries.jobs import clear_job_logs
from app.services.g2g.session_manager.background_refresh import refresh_all_configured_accounts
from app.sources_database import create_parse_sources_tables
from utils.logger import get_logger, setup_logging
from worker.g2g_tasks import run_g2g_cleanup, run_g2g_post
from worker.lolz_tasks import run_lolz_parse


setup_logging()
logger = get_logger(__name__)


def _build_redis_settings() -> RedisSettings:
    return build_redis_settings()


async def startup(ctx: dict) -> None:
    settings = get_settings()
    ensure_runtime_directories(settings.work_input_dir, DROPBOX_IMAGES_DIR)
    await create_all_tables()
    await create_parse_sources_tables()
    redis = ctx.get("redis")
    deleted_arq_keys = 0
    if redis is not None:
        arq_keys = await redis.keys("arq:*")
        if arq_keys:
            deleted_arq_keys = int(await redis.delete(*arq_keys))
    deleted_job_logs = await clear_job_logs()
    logger.info(
        "Cleared restart-ephemeral job state: arq_keys=%s job_logs=%s",
        deleted_arq_keys,
        deleted_job_logs,
    )
    refresh_summary = await refresh_all_configured_accounts()
    logger.info(
        "Cookie validation complete: ok=%s failed=%s total=%s",
        refresh_summary["profiles_refreshed"],
        refresh_summary["profiles_failed"],
        refresh_summary["profiles_total"],
    )
    logger.info("Worker startup complete: db=ok sources_db=ok dirs=ok")


class WorkerSettings:
    functions = [run_lolz_parse, run_g2g_cleanup, run_g2g_post]
    redis_settings = _build_redis_settings()
    on_startup = startup
    job_timeout = 60 * 60 * 4
    max_jobs = 5
