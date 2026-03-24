import asyncio
import threading
from datetime import datetime
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from utils.cookie_helper import normalize_z2u_cookie_file_key, resolve_z2u_cookie_path


@dataclass
class Z2UAuthState:
    username: str
    cookie_path: Path
    mutation_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    cookie_entries: list[dict[str, Any]] = field(default_factory=list)
    loaded: bool = False
    session_alive: bool | None = None
    last_check_at: datetime | None = None
    last_ok_at: datetime | None = None
    last_status_code: int | None = None
    last_error: str | None = None
    body_preview: str | None = None

    def load_cookie_entries(self, cookie_entries: list[dict[str, Any]]) -> None:
        self.cookie_entries = [dict(entry) for entry in cookie_entries]
        self.loaded = True

    def reset_runtime_state(self) -> None:
        self.cookie_entries = []
        self.loaded = False
        self.mark_session_unknown()

    def mark_session_unknown(self) -> None:
        self.session_alive = None
        self.last_check_at = None
        self.last_ok_at = None
        self.last_status_code = None
        self.last_error = None
        self.body_preview = None

    def mark_check_result(
        self,
        *,
        checked_at: datetime,
        session_alive: bool,
        status_code: int | None,
        error: str | None,
        body_preview: str | None,
    ) -> None:
        self.session_alive = session_alive
        self.last_check_at = checked_at
        self.last_status_code = status_code
        self.last_error = (str(error).strip() or None) if error is not None else None
        self.body_preview = (str(body_preview).strip() or None) if body_preview is not None else None
        if session_alive:
            self.last_ok_at = checked_at


@dataclass(frozen=True)
class Z2USessionHealthSnapshot:
    username: str
    cookie_path: Path
    loaded: bool
    session_alive: bool | None
    last_check_at: datetime | None
    last_ok_at: datetime | None
    last_status_code: int | None
    last_error: str | None
    body_preview: str | None


def get_z2u_session_health_snapshot(username: str, cookie_path: str | Path | None = None) -> Z2USessionHealthSnapshot:
    state = get_z2u_auth_state(username, cookie_path=cookie_path)
    return Z2USessionHealthSnapshot(
        username=state.username,
        cookie_path=state.cookie_path,
        loaded=state.loaded,
        session_alive=state.session_alive,
        last_check_at=state.last_check_at,
        last_ok_at=state.last_ok_at,
        last_status_code=state.last_status_code,
        last_error=state.last_error,
        body_preview=state.body_preview,
    )


_STATE_REGISTRY: dict[str, Z2UAuthState] = {}
_STATE_REGISTRY_LOCK = threading.Lock()


def get_z2u_auth_state(username: str, cookie_path: str | Path | None = None) -> Z2UAuthState:
    normalized_username = normalize_z2u_cookie_file_key(str(username or "").strip())
    resolved_cookie_path = (
        Path(cookie_path).resolve()
        if cookie_path is not None
        else resolve_z2u_cookie_path(normalized_username).resolve()
    )

    with _STATE_REGISTRY_LOCK:
        state = _STATE_REGISTRY.get(normalized_username)
        if state is None:
            state = Z2UAuthState(username=normalized_username, cookie_path=resolved_cookie_path)
            _STATE_REGISTRY[normalized_username] = state
            return state

        if state.cookie_path != resolved_cookie_path:
            raise ValueError(
                f"Z2U auth state for username '{normalized_username}' is already bound to "
                f"{state.cookie_path} and cannot be rebound to {resolved_cookie_path}"
            )
        return state


def reset_z2u_auth_state(username: str, cookie_path: str | Path | None = None) -> None:
    state = get_z2u_auth_state(username, cookie_path=cookie_path)
    state.reset_runtime_state()


def clear_z2u_auth_state_registry() -> None:
    with _STATE_REGISTRY_LOCK:
        _STATE_REGISTRY.clear()
