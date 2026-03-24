from __future__ import annotations

import contextvars
import logging
import sys
import uuid


DEFAULT_REQUEST_ID = "-"
DEFAULT_JOB_ID = "-"
_request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id",
    default=DEFAULT_REQUEST_ID,
)
_job_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "job_id",
    default=DEFAULT_JOB_ID,
)
_logging_configured = False


class LogContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = getattr(record, "request_id", _request_id_var.get())
        record.job_id = getattr(record, "job_id", _job_id_var.get())
        return True


def _normalize_level(level: int | str) -> int:
    if isinstance(level, int):
        return level
    level_name = str(level).strip().upper() or "INFO"
    resolved_level = getattr(logging, level_name, logging.INFO)
    return resolved_level if isinstance(resolved_level, int) else logging.INFO


def setup_logging(level: int | str = logging.INFO) -> None:
    global _logging_configured
    if _logging_configured:
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | req=%(request_id)s job=%(job_id)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    handler.addFilter(LogContextFilter())

    resolved_level = _normalize_level(level)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.setLevel(resolved_level)
    root_logger.addHandler(handler)

    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access", "arq"):
        logger = logging.getLogger(logger_name)
        logger.handlers.clear()
        logger.setLevel(resolved_level)
        logger.addHandler(handler)
        logger.propagate = False

    _logging_configured = True


def get_logger(name: str = "octopus") -> logging.Logger:
    setup_logging()
    return logging.getLogger(name)


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]


def set_request_id(request_id: str | None) -> contextvars.Token[str]:
    resolved_request_id = str(request_id or "").strip() or DEFAULT_REQUEST_ID
    return _request_id_var.set(resolved_request_id)


def reset_request_id(token: contextvars.Token[str]) -> None:
    _request_id_var.reset(token)


def clear_request_id() -> None:
    _request_id_var.set(DEFAULT_REQUEST_ID)


def set_job_id(job_id: str | None) -> contextvars.Token[str]:
    resolved_job_id = str(job_id or "").strip() or DEFAULT_JOB_ID
    return _job_id_var.set(resolved_job_id)


def reset_job_id(token: contextvars.Token[str]) -> None:
    _job_id_var.reset(token)


def clear_job_id() -> None:
    _job_id_var.set(DEFAULT_JOB_ID)
