from __future__ import annotations

from pathlib import Path


DROPBOX_IMAGES_DIR = "data/images_dropbox"


def ensure_runtime_directories(*directories: str) -> None:
    for directory in directories:
        Path(directory).mkdir(parents=True, exist_ok=True)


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
