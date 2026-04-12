from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from app.services.shared_profiles import (
    SharedProfileRow,
    get_default_profile_info_path as get_shared_profile_info_path,
    load_profiles,
    upsert_profile,
    write_profiles,
)
from utils.cookie_helper import resolve_g2g_cookie_path


PROFILE_INFO_PATH = get_shared_profile_info_path()


@dataclass(frozen=True)
class G2GProfileInfo:
    seller_id: str
    proxy_raw: str = ""
    username: str = ""
    status: str = ""

    @property
    def cookie_path(self) -> Path:
        return resolve_g2g_cookie_path(self.seller_id)

    @property
    def proxy_url(self) -> str | None:
        proxy_raw = str(self.proxy_raw or "").strip()
        if not proxy_raw:
            return None
        if proxy_raw.startswith(("http://", "https://", "socks5://", "socks5h://")):
            return proxy_raw

        parts = proxy_raw.split(":")
        if len(parts) == 2:
            host, port = parts
            return f"http://{host}:{port}"
        if len(parts) == 4:
            host, port, login, password = parts
            encoded_login = quote(login, safe="")
            encoded_password = quote(password, safe="")
            return f"http://{encoded_login}:{encoded_password}@{host}:{port}"
        raise ValueError(f"Unsupported proxy format for account {self.seller_id}: {proxy_raw!r}")


def get_default_profile_info_path() -> Path:
    return PROFILE_INFO_PATH


def load_profile_infos(path: Path | None = None) -> list[G2GProfileInfo]:
    return [
        G2GProfileInfo(
            seller_id=row.g2g_id,
            proxy_raw=row.proxy,
            username=row.username,
            status=row.status,
        )
        for row in load_profiles(path=path)
    ]


def load_profile_ids(path: Path | None = None) -> list[str]:
    return [profile.seller_id for profile in load_profile_infos(path)]


def get_profile_info(seller_id: str, path: Path | None = None) -> G2GProfileInfo:
    normalized_seller_id = str(seller_id or "").strip()
    for profile in load_profile_infos(path):
        if profile.seller_id == normalized_seller_id:
            return profile
    raise KeyError(f"G2G profile '{normalized_seller_id}' is not configured in data/profile-info.txt")


def upsert_profile_info(
    *,
    username: str,
    seller_id: str,
    proxy_raw: str = "",
    status: str,
    path: Path | None = None,
) -> bool:
    return upsert_profile(
        SharedProfileRow(
            username=str(username or "").strip(),
            g2g_id=str(seller_id or "").strip(),
            proxy=str(proxy_raw or "").strip(),
            status=str(status or "").strip(),
        ),
        path=path,
    )


def update_profile_proxy(
    seller_id: str,
    *,
    proxy_raw: str,
    path: Path | None = None,
) -> G2GProfileInfo:
    target_path = path or get_default_profile_info_path()
    normalized_seller_id = str(seller_id or "").strip()
    updated_proxy = "" if proxy_raw is None else str(proxy_raw)

    rows = load_profiles(path=target_path)
    updated_rows: list[SharedProfileRow] = []
    updated_profile: G2GProfileInfo | None = None

    for row in rows:
        if row.g2g_id != normalized_seller_id:
            updated_rows.append(row)
            continue

        updated_row = SharedProfileRow(
            username=row.username,
            g2g_id=row.g2g_id,
            proxy=updated_proxy,
            status=row.status,
        )
        updated_rows.append(updated_row)
        updated_profile = G2GProfileInfo(
            seller_id=updated_row.g2g_id,
            proxy_raw=updated_row.proxy,
            username=updated_row.username,
            status=updated_row.status,
        )

    if updated_profile is None:
        raise KeyError(f"G2G profile '{normalized_seller_id}' is not configured in data/profile-info.txt")

    write_profiles(updated_rows, path=target_path)
    return updated_profile
