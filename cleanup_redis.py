from __future__ import annotations

from redis import Redis

from app.config import get_settings


ARQ_KEY_PATTERN = "arq:*"


def cleanup_redis() -> int:
    redis = Redis.from_url(get_settings().redis_url)
    keys = list(redis.scan_iter(match=ARQ_KEY_PATTERN))
    if not keys:
        return 0
    return int(redis.delete(*keys))


def main() -> int:
    deleted_count = cleanup_redis()
    print(f"Redis cleanup complete. Removed {deleted_count} ARQ key(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
