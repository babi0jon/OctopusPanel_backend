from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from utils.cookie_helper import (
    build_cookie_map,
    normalize_cookie_entries,
    require_cookie_value,
    resolve_g2g_cookie_path,
    write_cookie_entries,
)
from utils.logger import get_logger

from .auth_state import extract_g2g_user_id_from_refresh_token, reset_g2g_auth_state
from .profile_info import G2GProfileInfo, update_profile_proxy, upsert_profile_info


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
        "Loading cookies for profile=%s username=%s status=%s cookie_count=%s",
        g2g_id,
        username,
        status,
        len(cookies),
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

    normalized_cookies = normalize_cookie_entries(cookies)
    cookie_map = build_cookie_map(normalized_cookies)
    required_values: dict[str, str] = {
        cookie_name: require_cookie_value(cookie_map, cookie_name)
        for cookie_name in REQUIRED_COOKIE_NAMES
    }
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
        "Saved cookies for profile=%s status=%s created_profile=%s path=%s",
        g2g_id,
        status,
        created_profile,
        cookie_path,
    )

    return CookieLoadResult(
        username=username,
        g2g_id=g2g_id,
        status=status,
        has_proxy=bool(proxy_raw),
        cookie_path=cookie_path,
        created_profile=created_profile,
    )


def update_existing_profile(
    *,
    profile: G2GProfileInfo,
    proxy_raw: str | None = None,
    cookies: list[dict[str, Any]] | None = None,
) -> CookieLoadResult:
    next_proxy = profile.proxy_raw if proxy_raw is None else str(proxy_raw)

    if cookies:
        normalized_cookies = normalize_cookie_entries(cookies)
        cookie_map = build_cookie_map(normalized_cookies)
        required_values: dict[str, str] = {
            cookie_name: require_cookie_value(cookie_map, cookie_name)
            for cookie_name in REQUIRED_COOKIE_NAMES
        }
        refresh_token = required_values["refresh_token"]
        refresh_token_user_id = extract_g2g_user_id_from_refresh_token(refresh_token)
        if refresh_token_user_id != profile.seller_id:
            raise ValueError(
                "Cookie refresh_token user id does not match provided profile_id"
            )

        write_cookie_entries(profile.cookie_path, normalized_cookies)
        reset_g2g_auth_state(profile.seller_id, cookie_path=profile.cookie_path)

    if proxy_raw is not None:
        profile = update_profile_proxy(
            profile.seller_id,
            proxy_raw=next_proxy,
        )

    return CookieLoadResult(
        username=profile.username,
        g2g_id=profile.seller_id,
        status=profile.status,
        has_proxy=bool(next_proxy),
        cookie_path=profile.cookie_path,
        created_profile=False,
    )
