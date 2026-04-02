from __future__ import annotations

import asyncio
import threading
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from utils.cookie_helper import resolve_g2g_cookie_path


@dataclass(frozen=True)
class G2GAuthSnapshot:
    user_id: str
    refresh_token: str
    active_device_token: str
    long_lived_token: str
    access_token: str
    access_token_exp: float

    def is_access_token_valid(self, *, now: float, min_valid_for_sec: float) -> bool:
        return bool(self.access_token) and now < (self.access_token_exp - min_valid_for_sec)


@dataclass
class G2GAuthState:
    profile_name: str
    cookie_path: Path
    mutation_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    cookie_entries: list[dict[str, Any]] = field(default_factory=list)
    user_id: str = ""
    refresh_token: str = ""
    active_device_token: str = ""
    long_lived_token: str = ""
    access_token: str = ""
    access_token_exp: float = 0.0
    loaded: bool = False

    def snapshot(self) -> G2GAuthSnapshot:
        return G2GAuthSnapshot(
            user_id=self.user_id,
            refresh_token=self.refresh_token,
            active_device_token=self.active_device_token,
            long_lived_token=self.long_lived_token,
            access_token=self.access_token,
            access_token_exp=self.access_token_exp,
        )

    def load_cookie_entries(
        self,
        *,
        cookie_entries: list[dict[str, Any]],
        user_id: str,
        refresh_token: str,
        active_device_token: str,
        long_lived_token: str,
    ) -> None:
        self.cookie_entries = deepcopy(cookie_entries)
        self.user_id = user_id
        self.refresh_token = refresh_token
        self.active_device_token = active_device_token
        self.long_lived_token = long_lived_token
        self.access_token = ""
        self.access_token_exp = 0.0
        self.loaded = True

    def apply_refresh_result(
        self,
        *,
        access_token: str,
        access_token_exp: float,
        refresh_token: str,
        active_device_token: str,
        long_lived_token: str,
    ) -> None:
        self.access_token = access_token
        self.access_token_exp = access_token_exp
        self.refresh_token = refresh_token
        self.active_device_token = active_device_token
        self.long_lived_token = long_lived_token

        updated = {
            "refresh_token": refresh_token,
            "active_device_token": active_device_token,
            "long_lived_token": long_lived_token,
        }
        for cookie in self.cookie_entries:
            cookie_name = str(cookie.get("name") or "").strip()
            if cookie_name in updated:
                cookie["value"] = updated[cookie_name]

    def reset_runtime_state(self) -> None:
        self.cookie_entries = []
        self.user_id = ""
        self.refresh_token = ""
        self.active_device_token = ""
        self.long_lived_token = ""
        self.access_token = ""
        self.access_token_exp = 0.0
        self.loaded = False

    def build_cookie_entries_for_save(self) -> list[dict[str, Any]]:
        return deepcopy(self.cookie_entries)


_STATE_REGISTRY: dict[str, G2GAuthState] = {}
_STATE_REGISTRY_LOCK = threading.Lock()


def get_g2g_auth_state(profile_name: str, cookie_path: str | Path | None = None) -> G2GAuthState:
    profile_name = str(profile_name or "").strip()
    resolved_cookie_path = (
        Path(cookie_path).resolve()
        if cookie_path is not None
        else resolve_g2g_cookie_path(profile_name).resolve()
    )

    with _STATE_REGISTRY_LOCK:
        state = _STATE_REGISTRY.get(profile_name)
        if state is None:
            state = G2GAuthState(
                profile_name=profile_name,
                cookie_path=resolved_cookie_path,
            )
            _STATE_REGISTRY[profile_name] = state
            return state

        if state.cookie_path != resolved_cookie_path:
            raise ValueError(
                f"G2G auth state for profile '{profile_name}' is already bound to "
                f"{state.cookie_path} and cannot be rebound to {resolved_cookie_path}"
            )
        return state


def reset_g2g_auth_state(profile_name: str, cookie_path: str | Path | None = None) -> None:
    state = get_g2g_auth_state(profile_name, cookie_path=cookie_path)
    state.reset_runtime_state()


def clear_g2g_auth_state_registry() -> None:
    with _STATE_REGISTRY_LOCK:
        _STATE_REGISTRY.clear()


def extract_g2g_user_id_from_refresh_token(
    refresh_token: str,
    *,
    error_cls: type[Exception] = ValueError,
) -> str:
    user_id = str(refresh_token or "").split(".", 1)[0].strip()
    if not user_id:
        raise error_cls("refresh_token does not contain a user_id prefix")
    return user_id
