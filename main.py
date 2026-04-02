from __future__ import annotations

import uvicorn

from app.config import get_required_env, load_root_env
from utils.logger import get_logger, setup_logging


setup_logging()
logger = get_logger(__name__)
load_root_env()


def main() -> int:
    logger.info("Starting application")
    uvicorn.run(
        "app.asgi:app",
        host=get_required_env("APP_HOST"),
        port=int(get_required_env("APP_PORT")),
        reload=False,
        log_config=None,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
