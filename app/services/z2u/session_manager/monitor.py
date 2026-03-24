from __future__ import annotations

import asyncio
from collections.abc import Iterable
from contextlib import suppress
from datetime import UTC, datetime
from typing import TypedDict

from utils.logger import get_logger

from .auth_state import get_z2u_auth_state
from .profile_info import Z2UProfileInfo, load_profile_infos
from .session import Z2USession


logger = get_logger(__name__)
DEFAULT_MONITOR_INTERVAL_SEC = 900


class Z2UMonitorStatusRow(TypedDict):
    username: str
    status: str
    has_cookie_file: bool
    session_alive: bool | None
    last_check_at: datetime | None
    last_ok_at: datetime | None
    last_error: str | None


class Z2USessionMonitor:
    def __init__(self, *, interval_sec: int = DEFAULT_MONITOR_INTERVAL_SEC) -> None:
        self.interval_sec = max(1, int(interval_sec))
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return

        self._task = asyncio.create_task(self._run(), name="z2u-session-monitor")
        logger.info("Z2U session monitor started: interval_sec=%s", self.interval_sec)

    async def stop(self) -> None:
        task = self._task
        if task is None:
            return

        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        self._task = None
        logger.info("Z2U session monitor stopped")

    async def _run(self) -> None:
        while True:
            await self.run_once()
            await asyncio.sleep(self.interval_sec)

    async def run_once(self) -> None:
        profiles = await asyncio.to_thread(load_profile_infos)
        if not profiles:
            logger.info("Z2U session monitor tick: no configured profiles")
            return

        logger.info("Z2U session monitor tick: profiles=%s", len(profiles))
        for profile in profiles:
            try:
                await self._check_profile(profile)
            except Exception as exc:
                logger.exception(
                    "Z2U session monitor failed for username=%s error=%s",
                    profile.username,
                    exc,
                )

    async def _check_profile(self, profile: Z2UProfileInfo) -> None:
        state = get_z2u_auth_state(profile.username, cookie_path=profile.cookie_path)
        if not profile.cookie_path.exists():
            state.mark_check_result(
                checked_at=datetime.now(UTC),
                session_alive=False,
                status_code=None,
                error=f"Z2U cookie file does not exist: {profile.cookie_path}",
                body_preview=None,
            )
            logger.warning(
                "Z2U session monitor skipped username=%s because cookie file is missing: %s",
                profile.username,
                profile.cookie_path,
            )
            return

        async with Z2USession(profile) as session:
            result = await session.check_alive()

        logger.info(
            "Z2U session monitor result: username=%s session_alive=%s status_code=%s error=%s",
            profile.username,
            result.session_alive,
            result.status_code,
            result.error,
        )


def build_z2u_monitor_status_rows(profiles: Iterable[Z2UProfileInfo]) -> list[Z2UMonitorStatusRow]:
    rows: list[Z2UMonitorStatusRow] = []
    for profile in profiles:
        state = get_z2u_auth_state(profile.username, cookie_path=profile.cookie_path)
        rows.append(
            {
                "username": profile.username,
                "status": profile.status,
                "has_cookie_file": profile.cookie_path.exists(),
                "session_alive": state.session_alive,
                "last_check_at": state.last_check_at,
                "last_ok_at": state.last_ok_at,
                "last_error": state.last_error,
            }
        )
    return rows
