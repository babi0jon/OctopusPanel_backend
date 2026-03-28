from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi

import app.models as app_models  # noqa: F401
from app.api import config as config_router
from app.api import g2g, jobs, listings, lolz, parse_runs, parse_sources, z2u
from app.arq_pool import create_arq_pool_or_fail_fast
from app.config import get_settings
from app.database import create_all_tables
from app.paths import DROPBOX_IMAGES_DIR, ensure_runtime_directories
from app.schemas.common import HealthResponse
from app.services.z2u.session_manager.monitor import Z2USessionMonitor
from app.sources_database import create_parse_sources_tables
from utils.logger import get_logger, new_request_id, reset_request_id, set_request_id, setup_logging


setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await create_all_tables()
        await create_parse_sources_tables()

        settings = get_settings()
        ensure_runtime_directories(settings.work_input_dir, DROPBOX_IMAGES_DIR)

        arq_pool = await create_arq_pool_or_fail_fast()
        app.state.arq_pool = arq_pool
        z2u_session_monitor = Z2USessionMonitor()
        await z2u_session_monitor.start()
        app.state.z2u_session_monitor = z2u_session_monitor
        logger.info("Startup complete: db=ok sources_db=ok redis=ok dirs=ok")
    except Exception:
        logger.exception("API startup failed")
        raise

    try:
        yield
    finally:
        pool = getattr(app.state, "arq_pool", None)
        if pool is not None:
            await pool.close()
            app.state.arq_pool = None
        z2u_session_monitor = getattr(app.state, "z2u_session_monitor", None)
        if z2u_session_monitor is not None:
            await z2u_session_monitor.stop()
            app.state.z2u_session_monitor = None
        logger.info("Shutdown complete")


app = FastAPI(
    title="Octopus Relister API",
    description="FastAPI backend for the Octopus Relister.",
    version="0.0.1",
    lifespan=lifespan,
)


def _normalize_openapi_nullable(schema: Any) -> Any:
    if isinstance(schema, list):
        return [_normalize_openapi_nullable(item) for item in schema]

    if not isinstance(schema, dict):
        return schema

    normalized = {
        key: _normalize_openapi_nullable(value)
        for key, value in schema.items()
    }

    for union_key in ("anyOf", "oneOf"):
        options = normalized.get(union_key)
        if not isinstance(options, list):
            continue

        null_options = [option for option in options if isinstance(option, dict) and option.get("type") == "null"]
        if not null_options:
            continue

        non_null_options = [option for option in options if option not in null_options]
        normalized["nullable"] = True

        if len(non_null_options) == 1:
            base_option = non_null_options[0]
            if isinstance(base_option, dict):
                merged = dict(base_option)
                for key, value in normalized.items():
                    if key != union_key:
                        merged[key] = value
                normalized = merged
            else:
                normalized[union_key] = non_null_options
        else:
            normalized[union_key] = non_null_options

        break

    return normalized


def custom_openapi() -> dict[str, Any]:
    cached_schema = app.openapi_schema
    if cached_schema is not None:
        return cached_schema

    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
        openapi_version="3.0.3",
    )
    normalized_schema = _normalize_openapi_nullable(openapi_schema)
    app.openapi_schema = normalized_schema
    return normalized_schema


app.openapi = custom_openapi


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    request_id = str(request.headers.get("X-Request-ID") or "").strip() or new_request_id()
    request.state.request_id = request_id
    request_context_token = set_request_id(request_id)

    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "HTTP request failed: method=%s path=%s query=%s headers=%s",
            request.method,
            request.url.path,
            request.url.query,
            dict(request.headers),
        )
        raise
    else:
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "HTTP request completed: method=%s path=%s status=%s query=%s",
            request.method,
            request.url.path,
            response.status_code,
            request.url.query,
        )
        return response
    finally:
        reset_request_id(request_context_token)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(config_router.router, prefix="/config", tags=["config"])
app.include_router(lolz.router, prefix="/lolz", tags=["lolz"])
app.include_router(g2g.router, prefix="/g2g", tags=["g2g"])
app.include_router(z2u.router, prefix="/z2u", tags=["z2u"])
app.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
app.include_router(listings.router, prefix="/listings", tags=["listings"])
app.include_router(parse_runs.router, prefix="/parse-runs", tags=["parse-runs"])
app.include_router(parse_sources.router, prefix="/parse-sources", tags=["parse-sources"])


@app.get("/health", tags=["health"], response_model=HealthResponse, summary="Health check")
async def health() -> HealthResponse:
    return HealthResponse(status="ok")
