"""Pydantic schemas for LOLZ parse operations."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LolzParseRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"example": {"max_accounts_per_link": 5}},
    )

    max_accounts_per_link: int = Field(
        ...,
        ge=1,
        description="Maximum number of accepted accounts to collect from each enabled LOLZ source link.",
    )
    selected_categories: list[str] | None = None


class ParseRunOut(BaseModel):
    id: int
    started_at: datetime
    finished_at: datetime | None
    total_items: int
    new_items: int

    model_config = {"from_attributes": True}
