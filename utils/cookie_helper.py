import json
import tempfile
from pathlib import Path
from typing import Any


COOKIE_ROOT = Path("/data/cookies")
G2G_COOKIE_FILE_LABEL = "G2G profile ID"


def ensure_cookie_directory(marketplace: str) -> Path:
    directory = COOKIE_ROOT / marketplace
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def resolve_cookie_path(marketplace: str, key: str, *, label: str) -> Path:
    return ensure_cookie_directory(marketplace) / f"{key}.json"

def resolve_g2g_cookie_path(profile_id: str) -> Path:
    return resolve_cookie_path("g2g", profile_id, label=G2G_COOKIE_FILE_LABEL)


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

    cookie_entries: list[dict[str, Any]] = []
    for entry in payload:
        if not isinstance(entry, dict):
            raise ValueError(f"Cookie file contains a non-object entry: {cookie_path}")
        cookie_entries.append(dict(entry))
    return cookie_entries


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
