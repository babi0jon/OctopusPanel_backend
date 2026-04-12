from __future__ import annotations

import json
import tempfile
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import requests

from app.config import AppSettings
from app.services.dropbox_imguploader.main import (
    DROPBOX_API,
    DROPBOX_CONTENT,
    IMAGE_NAMES,
    IMAGE_TYPES,
    IMAGES_DIR,
    get_settings_access_token,
)
from utils.logger import get_logger


logger = get_logger(__name__)


def ensure_folder(access_token: str, folder_path: str) -> None:
    response = requests.post(
        f"{DROPBOX_API}/2/files/create_folder_v2",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        json={"path": folder_path, "autorename": False},
        timeout=30,
    )
    if response.ok or response.status_code == 409:
        return
    raise RuntimeError(f"Dropbox create folder error {response.status_code}: {response.text}")


def upload_file(access_token: str, dropbox_path: str, content: bytes) -> None:
    response = requests.post(
        f"{DROPBOX_CONTENT}/2/files/upload",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Dropbox-API-Arg": json.dumps(
                {
                    "path": dropbox_path,
                    "mode": "overwrite",
                    "autorename": False,
                    "mute": True,
                }
            ),
            "Content-Type": "application/octet-stream",
        },
        data=content,
        timeout=60,
    )
    if response.ok:
        logger.info("Dropbox upload ok: %s", dropbox_path)
        return
    raise RuntimeError(f"Dropbox upload error {response.status_code}: {response.text}")


def get_or_create_link(access_token: str, dropbox_path: str) -> str:
    response = requests.post(
        f"{DROPBOX_API}/2/sharing/create_shared_link_with_settings",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        json={"path": dropbox_path},
        timeout=30,
    )
    if response.ok:
        url = response.json()["url"]
        logger.info("Dropbox link created: %s", dropbox_path)
        return url
    if response.status_code != 409:
        raise RuntimeError(f"Dropbox create link error {response.status_code}: {response.text}")

    response = requests.post(
        f"{DROPBOX_API}/2/sharing/list_shared_links",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        json={"path": dropbox_path, "direct_only": True},
        timeout=30,
    )
    if not response.ok:
        raise RuntimeError(f"Dropbox list links error {response.status_code}: {response.text}")
    links = response.json().get("links", [])
    target_path = dropbox_path.lower()
    for link in links:
        if not isinstance(link, dict):
            continue
        if link.get(".tag") != "file":
            continue
        if link.get("path_lower") != target_path:
            continue
        url = link.get("url")
        if isinstance(url, str) and url.strip():
            logger.info("Dropbox link reused: %s", dropbox_path)
            return url
    raise RuntimeError(f"No exact Dropbox shared link found for {dropbox_path}")


def to_direct_url(shared_url: str) -> str:
    parsed = urlparse(shared_url)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.pop("dl", None)
    query["raw"] = "1"
    return urlunparse(parsed._replace(query=urlencode(query)))


def build_image_map(item_id: str | int, images: dict[str, bytes], *, settings: AppSettings) -> dict[str, str]:
    access_token = get_settings_access_token(settings)
    folder_path = f"/{item_id}"
    ensure_folder(access_token, folder_path)

    image_map: dict[str, str] = {}
    for image_type in IMAGE_TYPES:
        dropbox_path = f"{folder_path}/{image_type}.png"
        upload_file(access_token, dropbox_path, images[image_type])
        shared_url = get_or_create_link(access_token, dropbox_path)
        image_map[IMAGE_NAMES[image_type]] = to_direct_url(shared_url)
    return image_map


def save_image_map(
    item_id: str | int,
    image_map: dict[str, str],
    *,
    output_dir: Path = IMAGES_DIR,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    target_path = output_dir / f"{item_id}.json"

    temp_handle = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=str(output_dir),
        suffix=".tmp",
        delete=False,
    )
    temp_path = Path(temp_handle.name)
    try:
        with temp_handle:
            json.dump(image_map, temp_handle, ensure_ascii=False)
        temp_path.replace(target_path)
    finally:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)
    return target_path


def save_fortnite_images(
    item_id: str | int,
    images: dict[str, bytes],
    *,
    settings: AppSettings,
) -> Path:
    image_map = build_image_map(item_id, images, settings=settings)
    return save_image_map(item_id, image_map)
