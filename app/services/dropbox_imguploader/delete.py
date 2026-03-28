from __future__ import annotations

from pathlib import Path

import requests

from app.config import AppSettings
from app.services.dropbox_imguploader.main import DROPBOX_API, IMAGES_DIR, get_settings_access_token


def delete_folder(access_token: str, folder_path: str) -> dict:
    response = requests.post(
        f"{DROPBOX_API}/2/files/delete_v2",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        json={"path": folder_path},
        timeout=30,
    )
    if response.ok:
        return response.json()
    if response.status_code == 409:
        return {}
    raise RuntimeError(f"Dropbox delete error {response.status_code}: {response.text}")


def delete_local_image_map(item_id: str | int, *, output_dir: Path = IMAGES_DIR) -> bool:
    path = output_dir / f"{item_id}.json"
    if not path.exists():
        return False
    path.unlink()
    return True


def delete_item_folder(item_id: str | int, *, settings: AppSettings) -> dict:
    access_token = get_settings_access_token(settings)
    return delete_folder(access_token, f"/{item_id}")


def delete_fortnite_images(item_id: str | int, *, settings: AppSettings) -> dict:
    deleted_remote = delete_item_folder(item_id, settings=settings)
    deleted_local = delete_local_image_map(item_id)
    return {
        "remote": deleted_remote,
        "local_deleted": deleted_local,
    }
