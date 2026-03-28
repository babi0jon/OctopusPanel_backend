from __future__ import annotations

from pathlib import Path

import requests

from app.config import AppSettings
from app.paths import DROPBOX_IMAGES_DIR


DROPBOX_API = "https://api.dropboxapi.com"
DROPBOX_CONTENT = "https://content.dropboxapi.com"
IMAGES_DIR = Path(DROPBOX_IMAGES_DIR)

IMAGE_TYPES = ("skins", "pickaxes", "dances", "gliders")
IMAGE_NAMES = {
    "skins": "Skins",
    "pickaxes": "Pickaxes",
    "dances": "Dances",
    "gliders": "Gliders",
}


def get_access_token(app_key: str, app_secret: str, refresh_token: str) -> str:
    response = requests.post(
        f"{DROPBOX_API}/oauth2/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": app_key,
            "client_secret": app_secret,
        },
        timeout=30,
    )
    if not response.ok:
        raise RuntimeError(f"Dropbox token error {response.status_code}: {response.text}")
    return response.json()["access_token"]


def get_settings_access_token(settings: AppSettings) -> str:
    return get_access_token(
        settings.dropbox_app_key,
        settings.dropbox_app_secret,
        settings.dropbox_refresh_token,
    )
