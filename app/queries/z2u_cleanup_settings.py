from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Z2UCleanupSettings


SETTINGS_ROW_ID = 1
DEFAULT_INTERVAL_SEC = 60 * 60


async def get_z2u_cleanup_settings(db: AsyncSession) -> Z2UCleanupSettings | None:
    statement = select(Z2UCleanupSettings).where(Z2UCleanupSettings.id == SETTINGS_ROW_ID)
    return (await db.execute(statement)).scalar_one_or_none()


async def upsert_z2u_cleanup_settings(
    db: AsyncSession,
    *,
    enabled: bool,
    interval_sec: int | None = None,
    last_job_id: str | None = None,
    next_run_at: datetime | None = None,
) -> Z2UCleanupSettings:
    settings = await get_z2u_cleanup_settings(db)
    if settings is None:
        settings = Z2UCleanupSettings(
            id=SETTINGS_ROW_ID,
            enabled=bool(enabled),
            interval_sec=int(interval_sec or DEFAULT_INTERVAL_SEC),
            last_job_id=last_job_id,
            next_run_at=next_run_at,
        )
        db.add(settings)
    else:
        settings.enabled = bool(enabled)
        if interval_sec is not None:
            settings.interval_sec = int(interval_sec)
        settings.last_job_id = last_job_id
        settings.next_run_at = next_run_at

    await db.commit()
    await db.refresh(settings)
    return settings


async def disable_z2u_cleanup_settings(db: AsyncSession) -> Z2UCleanupSettings:
    return await upsert_z2u_cleanup_settings(
        db,
        enabled=False,
        last_job_id=None,
        next_run_at=None,
    )
