from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

from app.paths import DROPBOX_IMAGES_DIR, WORK_INPUT_DIR, ensure_runtime_directories


CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "config.json"
LOCAL_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "config.local.json"
ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
RESTART_REQUIRED_FIELDS = frozenset()
PUBLIC_CONFIG_FIELDS = frozenset({"lolz_api_token", "telegram_bot_token", "telegram_user_id"})


@dataclass(frozen=True)
class AppSettings:
    lolz_api_token: str
    telegram_bot_token: str
    telegram_user_id: str
    dropbox_app_key: str
    dropbox_app_secret: str
    dropbox_refresh_token: str
    redis_url: str
    database_url: str
    work_input_dir: str


def _default_config_data() -> dict[str, object]:
    return {
        "lolz_api_token": "",
        "telegram_bot_token": "",
        "telegram_user_id": "",
        "dropbox_app_key": "",
        "dropbox_app_secret": "",
        "dropbox_refresh_token": "",
    }


def load_root_env() -> None:
    if not ENV_PATH.exists():
        raise RuntimeError(f"Missing required runtime env file: {ENV_PATH}")

    for raw_line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue

        name, value = line.split("=", 1)
        env_name = name.strip()
        if not env_name:
            continue

        os.environ[env_name] = value.strip()


def get_required_env(name: str) -> str:
    value = str(os.environ.get(name, "")).strip()
    if not value:
        raise RuntimeError(f"Missing required runtime variable {name} in {ENV_PATH}")
    return value


def get_parse_sources_database_url() -> str:
    return get_required_env("PARSE_SOURCES_DATABASE_URL")


def _hardcoded_runtime_settings() -> dict[str, str]:
    return {
        "redis_url": get_required_env("REDIS_URL"),
        "database_url": get_required_env("DATABASE_URL"),
        "work_input_dir": WORK_INPUT_DIR,
    }


def _all_settings_field_names() -> tuple[str, ...]:
    return (
        "lolz_api_token",
        "telegram_bot_token",
        "telegram_user_id",
        "dropbox_app_key",
        "dropbox_app_secret",
        "dropbox_refresh_token",
        "redis_url",
        "database_url",
        "work_input_dir",
    )


def get_restart_required_on_change_fields() -> list[str]:
    return sorted(RESTART_REQUIRED_FIELDS)


def get_live_update_fields() -> list[str]:
    return sorted(set(_default_config_data()) - RESTART_REQUIRED_FIELDS)


def get_changed_settings_fields(previous: AppSettings, current: AppSettings) -> list[str]:
    changed_fields: list[str] = []
    for field_name in _all_settings_field_names():
        if getattr(previous, field_name) != getattr(current, field_name):
            changed_fields.append(field_name)
    return sorted(changed_fields)


def get_restart_required_changed_fields(previous: AppSettings, current: AppSettings) -> list[str]:
    return [
        field_name
        for field_name in get_changed_settings_fields(previous, current)
        if field_name in RESTART_REQUIRED_FIELDS
    ]


def _normalize_config_data(data: Mapping[str, object]) -> dict[str, object]:
    normalized = _default_config_data()
    for key in (
        "lolz_api_token",
        "telegram_bot_token",
        "telegram_user_id",
        "dropbox_app_key",
        "dropbox_app_secret",
        "dropbox_refresh_token",
    ):
        if key in data and data[key] is not None:
            normalized[key] = str(data[key]).strip()
    return normalized


def _load_json_file(path: Path) -> dict[str, object]:
    if not path.exists():
        return {}

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RuntimeError(f"Failed to read config file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Config file contains invalid JSON: {path}") from exc

    if not isinstance(payload, dict):
        raise RuntimeError(f"Config file must contain a JSON object: {path}")
    return payload


def load_raw_config() -> dict[str, object]:
    merged = _default_config_data()

    base_data = _normalize_config_data(_load_json_file(CONFIG_PATH))
    merged.update(base_data)

    local_data = _load_json_file(LOCAL_CONFIG_PATH)
    local_keys = set(_default_config_data())
    normalized_local = _normalize_config_data(local_data)
    for key in local_keys:
        if key in local_data:
            merged[key] = normalized_local[key]

    return merged


def _settings_from_data(data: Mapping[str, object]) -> AppSettings:
    runtime_settings = _hardcoded_runtime_settings()
    return AppSettings(
        lolz_api_token=str(data["lolz_api_token"]),
        telegram_bot_token=str(data["telegram_bot_token"]),
        telegram_user_id=str(data["telegram_user_id"]),
        dropbox_app_key=str(data["dropbox_app_key"]),
        dropbox_app_secret=str(data["dropbox_app_secret"]),
        dropbox_refresh_token=str(data["dropbox_refresh_token"]),
        redis_url=runtime_settings["redis_url"],
        database_url=runtime_settings["database_url"],
        work_input_dir=runtime_settings["work_input_dir"],
    )


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    return _settings_from_data(load_raw_config())


def reload_settings() -> AppSettings:
    get_settings.cache_clear()
    return get_settings()


def save_settings(**updates: object | None) -> AppSettings:
    normalized = load_raw_config()

    for key, value in updates.items():
        if key not in normalized:
            continue

        if value is None:
            normalized[key] = ""
            continue

        normalized[key] = value

    normalized = _normalize_config_data(normalized)
    LOCAL_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOCAL_CONFIG_PATH.write_text(
        json.dumps(normalized, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    ensure_runtime_directories(WORK_INPUT_DIR, DROPBOX_IMAGES_DIR)
    return reload_settings()


def save_public_settings(**updates: object | None) -> AppSettings:
    public_updates = {
        key: value
        for key, value in updates.items()
        if key in PUBLIC_CONFIG_FIELDS
    }
    return save_settings(**public_updates)


def build_public_config(
    settings: AppSettings | None = None,
    *,
    previous_settings: AppSettings | None = None,
) -> dict[str, object]:
    _ = previous_settings
    resolved_settings = settings or get_settings()
    return {
        "lolz_api_token": resolved_settings.lolz_api_token,
        "telegram_bot_token": resolved_settings.telegram_bot_token,
        "telegram_user_id": resolved_settings.telegram_user_id,
    }


def settings_as_dict(settings: AppSettings | None = None) -> dict[str, object]:
    resolved_settings = settings or get_settings()
    return asdict(resolved_settings)


load_root_env()
