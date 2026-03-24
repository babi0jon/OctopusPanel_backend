from __future__ import annotations

import uvicorn

from utils.logger import get_logger, setup_logging


setup_logging()
logger = get_logger(__name__)


def main() -> int:
    logger.info("Starting application")
    uvicorn.run("app.asgi:app", host="127.0.0.1", port=8000, reload=False, log_config=None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
