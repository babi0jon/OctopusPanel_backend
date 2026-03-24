from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from utils.cookie_helper import normalize_cookie_key


PROFILE_INFO_PATH = Path(__file__).resolve().parents[2] / "data" / "profile-info.txt"
PROFILE_INFO_HEADER = ("Platform", "Username", "G2G ID", "Proxy", "Status")
SUPPORTED_PLATFORMS = frozenset({"g2g", "z2u"})


@dataclass(frozen=True)
class SharedProfileRow:
    platform: str
    username: str
    g2g_id: str
    proxy: str
    status: str


def get_default_profile_info_path() -> Path:
    return PROFILE_INFO_PATH


def load_profiles(*, path: Path | None = None) -> list[SharedProfileRow]:
    target_path = path or get_default_profile_info_path()
    if not target_path.exists():
        return []

    with target_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle, delimiter=";"))

    if not rows:
        return []

    header = tuple(str(value or "").replace("\ufeff", "").strip() for value in rows[0])
    if header != PROFILE_INFO_HEADER:
        raise ValueError(
            "Invalid profile info header. Expected: Platform;Username;G2G ID;Proxy;Status"
        )

    return [_build_row(raw_row) for raw_row in rows[1:] if raw_row and any(str(value or "").strip() for value in raw_row)]


def load_profiles_for_platform(platform: str, *, path: Path | None = None) -> list[SharedProfileRow]:
    normalized_platform = _normalize_platform(platform)
    return [row for row in load_profiles(path=path) if row.platform == normalized_platform]


def upsert_profile(row: SharedProfileRow, *, path: Path | None = None) -> bool:
    target_path = path or get_default_profile_info_path()
    normalized_row = _validate_row(row)
    existing_rows = load_profiles(path=target_path)

    created = True
    updated_rows: list[SharedProfileRow] = []
    target_key = _row_key(normalized_row)
    for existing_row in existing_rows:
        if _row_key(existing_row) == target_key:
            updated_rows.append(normalized_row)
            created = False
            continue
        updated_rows.append(existing_row)

    if created:
        updated_rows.append(normalized_row)

    write_profiles(updated_rows, path=target_path)
    return created


def write_profiles(rows: list[SharedProfileRow], *, path: Path | None = None) -> None:
    target_path = path or get_default_profile_info_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    normalized_rows = [_validate_row(row) for row in rows]
    with target_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\n")
        writer.writerow(PROFILE_INFO_HEADER)
        for row in normalized_rows:
            writer.writerow([row.platform, row.username, row.g2g_id, row.proxy, row.status])


def _build_row(raw_row: list[str]) -> SharedProfileRow:
    normalized_row = [str(value or "").strip() for value in raw_row]
    while len(normalized_row) < len(PROFILE_INFO_HEADER):
        normalized_row.append("")
    if len(normalized_row) > len(PROFILE_INFO_HEADER):
        raise ValueError("Invalid profile info row: too many columns")

    platform, username, g2g_id, proxy, status = normalized_row
    return _validate_row(
        SharedProfileRow(
            platform=platform,
            username=username,
            g2g_id=g2g_id,
            proxy=proxy,
            status=status,
        )
    )


def _validate_row(row: SharedProfileRow) -> SharedProfileRow:
    platform = _normalize_platform(row.platform)
    username = normalize_cookie_key(str(row.username or "").strip(), label="Username")
    g2g_id = str(row.g2g_id or "").strip()
    proxy = str(row.proxy or "").strip()
    status = str(row.status or "").strip()

    if not status:
        raise ValueError("Status is required")

    if platform == "g2g":
        normalized_g2g_id = normalize_cookie_key(g2g_id, label="G2G ID")
        return SharedProfileRow(
            platform=platform,
            username=username,
            g2g_id=normalized_g2g_id,
            proxy=proxy,
            status=status,
        )

    if g2g_id:
        raise ValueError("Z2U rows must have empty G2G ID")
    if proxy:
        raise ValueError("Z2U rows must have empty Proxy")
    return SharedProfileRow(
        platform=platform,
        username=username,
        g2g_id="",
        proxy="",
        status=status,
    )


def _normalize_platform(platform: str) -> str:
    normalized_platform = str(platform or "").strip().lower()
    if normalized_platform not in SUPPORTED_PLATFORMS:
        raise ValueError("Platform must be 'g2g' or 'z2u'")
    return normalized_platform


def _row_key(row: SharedProfileRow) -> tuple[str, str]:
    if row.platform == "g2g":
        return (row.platform, row.g2g_id)
    return (row.platform, row.username)
