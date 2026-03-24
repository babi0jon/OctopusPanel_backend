from dataclasses import dataclass
from pathlib import Path
from typing import Any

from utils.cookie_helper import normalize_z2u_cookie_file_key, resolve_z2u_cookie_path, write_cookie_entries
from utils.logger import get_logger

from .auth_state import reset_z2u_auth_state
from .profile_info import upsert_profile_info


logger = get_logger(__name__)
TRACKED_COOKIE_NAMES = frozenset({"Z2U_SESSID", "cf_clearance"})


@dataclass(frozen=True)
class CookieLoadResult:
    username: str
    status: str
    cookie_path: Path
    created_profile: bool


def load_cookies_for_profile(
    *,
    username: str,
    cookies: list[dict[str, Any]],
    status: str,
) -> CookieLoadResult:
    logger.info(
        "Loading Z2U cookies for username=%s status=%s cookies=%s",
        username,
        status,
        cookies,
    )

    normalized_username = normalize_z2u_cookie_file_key(str(username or "").strip())
    normalized_status = str(status or "").strip()

    if not cookies:
        raise ValueError("Cookies array cannot be empty")
    if not normalized_status:
        raise ValueError("Status is required")

    normalized_cookies = _normalize_cookie_entries(cookies)

    cookie_path = resolve_z2u_cookie_path(normalized_username)
    write_cookie_entries(cookie_path, normalized_cookies)
    reset_z2u_auth_state(normalized_username, cookie_path=cookie_path)

    created_profile = upsert_profile_info(username=normalized_username, status=normalized_status)

    logger.info(
        "Saved Z2U cookies for username=%s status=%s cookie_path=%s created_profile=%s",
        normalized_username,
        normalized_status,
        cookie_path,
        created_profile,
    )

    return CookieLoadResult(
        username=normalized_username,
        status=normalized_status,
        cookie_path=cookie_path,
        created_profile=created_profile,
    )


def _normalize_cookie_entries(cookies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized_entries: list[dict[str, Any]] = []
    for entry in cookies:
        if not isinstance(entry, dict):
            raise ValueError("Each cookie entry must be an object")
        normalized_entry = dict(entry)
        cookie_name = str(normalized_entry.get("name") or "").strip()
        cookie_value = normalized_entry.get("value")
        if cookie_name not in TRACKED_COOKIE_NAMES or cookie_value in {None, ""}:
            continue
        normalized_entry["name"] = cookie_name
        normalized_entries.append(normalized_entry)

    if not normalized_entries:
        raise ValueError("Cookies must include Z2U_SESSID or cf_clearance")
    if not any(cookie.get("name") == "Z2U_SESSID" for cookie in normalized_entries):
        raise ValueError("Cookies must include Z2U_SESSID")
    return normalized_entries
