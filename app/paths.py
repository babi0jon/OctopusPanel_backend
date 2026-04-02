from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse


WORK_INPUT_DIR = "data/input"
DROPBOX_IMAGES_DIR = "data/images_dropbox"


def ensure_runtime_directories(*directories: str) -> None:
    for directory in directories:
        Path(directory).mkdir(parents=True, exist_ok=True)


def resolve_sqlite_database_path(database_url: str) -> Path | None:
    parsed = urlparse(database_url)
    if parsed.scheme != "sqlite+aiosqlite":
        return None

    database_path_text = parsed.path
    if database_path_text.startswith("/./"):
        database_path_text = database_path_text[1:]
    if not database_path_text:
        raise RuntimeError(f"Invalid SQLite database URL: {database_url!r}")

    return Path(database_path_text)


def ensure_sqlite_parent_dir(database_url: str, *, env_name: str) -> None:
    database_path = resolve_sqlite_database_path(database_url)
    if database_path is None:
        return

    try:
        database_path.parent.mkdir(parents=True, exist_ok=True)
    except PermissionError as exc:
        raise RuntimeError(
            f"{env_name} points to an unwritable SQLite path: {database_path}. "
            "For this project it must point to a writable file under ./data."
        ) from exc
    except OSError as exc:
        raise RuntimeError(
            f"Failed to prepare the SQLite directory for {env_name}: {database_path.parent}"
        ) from exc


def resolve_relative_path(root_dir: str, relative_path: str) -> Path:
    root = Path(root_dir).resolve()
    candidate = Path(str(relative_path).strip())

    if not str(candidate):
        raise ValueError("Path cannot be empty")
    if candidate.is_absolute():
        raise ValueError("Absolute paths are not allowed")

    resolved = (root / candidate).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("Path must stay inside the configured working directory") from exc

    return resolved
