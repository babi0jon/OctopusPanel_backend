from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from utils.cookie_helper import resolve_g2g_cookie_path, write_cookie_entries
from utils.logger import get_logger

from .auth_state import extract_g2g_user_id_from_refresh_token, reset_g2g_auth_state
from .profile_info import upsert_profile_info


REQUIRED_COOKIE_NAMES = ("refresh_token", "active_device_token", "long_lived_token")
logger = get_logger(__name__)


@dataclass(frozen=True)
class CookieLoadResult:
    username: str
    g2g_id: str
    status: str
    has_proxy: bool
    cookie_path: Path
    created_profile: bool


def load_cookies_for_profile(
    *,
    username: str,
    g2g_id: str,
    cookies: list[dict[str, Any]],
    proxy_raw: str = "",
    status: str,
) -> CookieLoadResult:
    logger.info(
        "Loading cookies for profile: username=%s g2g_id=%s proxy_raw=%s status=%s cookies=%s",
        username,
        g2g_id,
        proxy_raw,
        status,
        cookies,
    )

    username = str(username or "").strip()
    g2g_id = str(g2g_id or "").strip()
    proxy_raw = str(proxy_raw or "").strip()
    status = str(status or "").strip()

    if not username:
        raise ValueError("Username is required")
    if not status:
        raise ValueError("Status is required")
    if not cookies:
        raise ValueError("Cookies array cannot be empty")

    normalized_cookies = _normalize_cookie_entries(cookies)
    cookie_map = _build_cookie_map(normalized_cookies)
    required_values: dict[str, str] = {
        cookie_name: _require_cookie_value(cookie_map, cookie_name)
        for cookie_name in REQUIRED_COOKIE_NAMES
    }
    logger.info(
        "Validated cookie payload: g2g_id=%s cookie_map=%s required_values=%s",
        g2g_id,
        cookie_map,
        required_values,
    )
    refresh_token = required_values["refresh_token"]

    refresh_token_user_id = extract_g2g_user_id_from_refresh_token(refresh_token)
    if refresh_token_user_id != g2g_id:
        raise ValueError(
            "Cookie refresh_token user id does not match provided profile_id"
        )

    cookie_path = resolve_g2g_cookie_path(g2g_id)
    write_cookie_entries(cookie_path, normalized_cookies)
    reset_g2g_auth_state(g2g_id, cookie_path=cookie_path)

    created_profile = upsert_profile_info(
        username=username,
        seller_id=g2g_id,
        proxy_raw=proxy_raw,
        status=status,
    )

    logger.info(
        "Saved cookies for profile: username=%s g2g_id=%s proxy_raw=%s status=%s cookie_path=%s created_profile=%s",
        username,
        g2g_id,
        proxy_raw,
        status,
        cookie_path,
        created_profile,
    )

    return CookieLoadResult(
        username=username,
        g2g_id=g2g_id,
        status=status,
        has_proxy=bool(proxy_raw),
        cookie_path=cookie_path,
        created_profile=created_profile,
    )


def _normalize_cookie_entries(cookies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized_entries: list[dict[str, Any]] = []
    for entry in cookies:
        if not isinstance(entry, dict):
            raise ValueError("Each cookie entry must be an object")
        normalized_entries.append(dict(entry))
    return normalized_entries


def _build_cookie_map(cookies: list[dict[str, Any]]) -> dict[str, str]:
    cookie_map: dict[str, str] = {}
    for cookie in cookies:
        name = str(cookie.get("name") or "").strip()
        value = str(cookie.get("value") or "")
        if name:
            cookie_map[name] = value
    return cookie_map


def _require_cookie_value(cookie_map: dict[str, str], cookie_name: str) -> str:
    value = str(cookie_map.get(cookie_name) or "").strip()
    if not value:
        raise ValueError(f"Cookie '{cookie_name}' is required")
    return value
