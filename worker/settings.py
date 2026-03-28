from __future__ import annotations

from arq.connections import RedisSettings

from app.arq_pool import build_redis_settings
from app.config import get_settings
from app.database import create_all_tables
from app.paths import DROPBOX_IMAGES_DIR, ensure_runtime_directories
from app.sources_database import create_parse_sources_tables
from utils.logger import get_logger, setup_logging
from worker.g2g_tasks import run_g2g_cleanup, run_g2g_post
from worker.lolz_tasks import run_lolz_parse
from worker.z2u_tasks import run_z2u_cleanup, run_z2u_post


setup_logging()
logger = get_logger(__name__)


def _build_redis_settings() -> RedisSettings:
    return build_redis_settings()


async def startup(ctx: dict) -> None:
    _ = ctx
    settings = get_settings()
    ensure_runtime_directories(settings.work_input_dir, DROPBOX_IMAGES_DIR)
    await create_all_tables()
    await create_parse_sources_tables()
    logger.info("Worker startup complete: db=ok sources_db=ok dirs=ok")


class WorkerSettings:
    functions = [run_lolz_parse, run_g2g_cleanup, run_g2g_post, run_z2u_cleanup, run_z2u_post]
    redis_settings = _build_redis_settings()
    on_startup = startup
    job_timeout = 60 * 60 * 4
    max_jobs = 5
