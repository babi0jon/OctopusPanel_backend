from __future__ import annotations

import asyncio

from fastapi import APIRouter

from app.config import build_public_config, save_public_settings
from app.schemas.config import ConfigOut, ConfigUpdate
from utils.logger import get_logger


router = APIRouter()
logger = get_logger(__name__)


@router.get("", response_model=ConfigOut, summary="Get public config")
async def get_config() -> ConfigOut:
    public_config = build_public_config()
    logger.info("Returning public config: %s", public_config)
    return ConfigOut(**public_config)


@router.patch("", response_model=ConfigOut, summary="Update public config")
async def update_config(payload: ConfigUpdate) -> ConfigOut:
    updates = payload.model_dump(exclude_unset=True)
    logger.info("Config update requested: %s", updates)
    updated_settings = await asyncio.to_thread(
        save_public_settings,
        **updates,
    )
    public_config = build_public_config(updated_settings)
    logger.info("Config update applied: %s", public_config)
    return ConfigOut(**public_config)
