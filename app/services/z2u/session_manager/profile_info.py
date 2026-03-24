from dataclasses import dataclass
from pathlib import Path

from app.services.shared_profiles import (
    SharedProfileRow,
    get_default_profile_info_path as get_shared_profile_info_path,
    load_profiles_for_platform,
    upsert_profile,
)
from utils.cookie_helper import normalize_z2u_cookie_file_key, resolve_z2u_cookie_path


PROFILE_INFO_PATH = get_shared_profile_info_path()


@dataclass(frozen=True)
class Z2UProfileInfo:
    username: str
    status: str = ""

    @property
    def cookie_path(self) -> Path:
        return resolve_z2u_cookie_path(self.username)


def get_default_profile_info_path() -> Path:
    return PROFILE_INFO_PATH


def load_profile_infos(path: Path | None = None) -> list[Z2UProfileInfo]:
    return [
        Z2UProfileInfo(username=row.username, status=row.status)
        for row in load_profiles_for_platform("z2u", path=path)
    ]


def get_profile_info(username: str, path: Path | None = None) -> Z2UProfileInfo:
    normalized_username = normalize_z2u_cookie_file_key(str(username or "").strip())
    for profile in load_profile_infos(path):
        if profile.username == normalized_username:
            return profile
    raise KeyError(f"Z2U username '{normalized_username}' is not configured in data/profile-info.txt")


def upsert_profile_info(
    *,
    username: str,
    status: str,
    path: Path | None = None,
) -> bool:
    return upsert_profile(
        SharedProfileRow(
            platform="z2u",
            username=str(username or "").strip(),
            g2g_id="",
            proxy="",
            status=str(status or "").strip(),
        ),
        path=path,
    )
