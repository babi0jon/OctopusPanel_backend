from __future__ import annotations

from urllib.parse import urlparse

from arq.connections import ArqRedis, RedisSettings, create_pool

from app.config import get_settings


def build_redis_settings() -> RedisSettings:
    parsed = urlparse(get_settings().redis_url)
    return RedisSettings(
        host=parsed.hostname or "localhost",
        port=parsed.port or 6379,
        database=int(parsed.path.lstrip("/") or 0),
        password=parsed.password or None,
        conn_retries=0,
    )


async def create_arq_pool_or_fail_fast() -> ArqRedis:
    settings = build_redis_settings()
    try:
        return await create_pool(settings)
    except Exception:
        raise RuntimeError(
            f"Redis is unavailable at {settings.host}:{settings.port}/{settings.database}. "
            "Start Redis first or update the hardcoded Redis URL in app/config.py."
        ) from None
