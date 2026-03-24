from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ConfigOut(BaseModel):
    lolz_api_token: str
    telegram_bot_token: str
    telegram_user_id: str


class ConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lolz_api_token: str | None = Field(default=None)
    telegram_bot_token: str | None = Field(default=None)
    telegram_user_id: str | None = Field(default=None)
