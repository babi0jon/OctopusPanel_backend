import json
import tempfile
from pathlib import Path
from typing import Any, Mapping


COOKIE_ROOT = Path("data/cookies")
G2G_COOKIE_FILE_LABEL = "G2G profile ID"


def ensure_cookie_directory(marketplace: str) -> Path:
    directory = COOKIE_ROOT / marketplace
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def resolve_cookie_path(marketplace: str, key: str, *, label: str) -> Path:
    return ensure_cookie_directory(marketplace) / f"{key}.json"


def resolve_g2g_cookie_path(profile_id: str) -> Path:
    return resolve_cookie_path("g2g", profile_id, label=G2G_COOKIE_FILE_LABEL)


def normalize_cookie_entries(
    cookies: list[dict[str, Any]],
    *,
    error_cls: type[Exception] = ValueError,
    invalid_entry_message: str = "Each cookie entry must be an object",
) -> list[dict[str, Any]]:
    normalized_entries: list[dict[str, Any]] = []
    for entry in cookies:
        if not isinstance(entry, dict):
            raise error_cls(invalid_entry_message)
        normalized_entries.append(dict(entry))
    return normalized_entries


def build_cookie_map(cookie_entries: list[dict[str, Any]]) -> dict[str, str]:
    cookie_map: dict[str, str] = {}
    for entry in cookie_entries:
        name = str(entry.get("name") or "").strip()
        value = str(entry.get("value") or "")
        if name:
            cookie_map[name] = value
    return cookie_map


def require_cookie_value(
    cookie_map: Mapping[str, str],
    cookie_name: str,
    *,
    error_cls: type[Exception] = ValueError,
    missing_message: str | None = None,
) -> str:
    value = str(cookie_map.get(cookie_name) or "").strip()
    if not value:
        raise error_cls(missing_message or f"Cookie '{cookie_name}' is required")
    return value


def read_cookie_entries(cookie_path: Path) -> list[dict[str, Any]]:
    if not cookie_path.exists():
        raise FileNotFoundError(str(cookie_path))

    try:
        payload = json.loads(cookie_path.read_text(encoding="utf-8"))
    except OSError:
        raise
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid cookie JSON: {cookie_path}") from exc

    if not isinstance(payload, list):
        raise ValueError(f"Cookie file must contain a JSON array: {cookie_path}")

    return normalize_cookie_entries(
        payload,
        invalid_entry_message=f"Cookie file contains a non-object entry: {cookie_path}",
    )


def write_cookie_entries(cookie_path: Path, cookie_entries: list[dict[str, Any]]) -> None:
    cookie_path.parent.mkdir(parents=True, exist_ok=True)

    temp_handle = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=str(cookie_path.parent),
        suffix=".tmp",
        delete=False,
    )
    temp_path = Path(temp_handle.name)
    try:
        with temp_handle:
            json.dump(cookie_entries, temp_handle, indent=2, ensure_ascii=False)
        temp_path.replace(cookie_path)
    finally:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)
