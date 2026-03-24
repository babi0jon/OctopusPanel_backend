"""Pydantic schemas for listing queries and updates."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.json_schema import SkipJsonSchema

from app.models import ListingStatus
from app.shared_types import DEFAULT_MARKETPLACE, normalize_marketplace_name


class ListingOut(BaseModel):
    id: int
    parse_run_id: int
    source_item_id: str
    url: str
    title: str
    description: str
    price: str
    marketplace: str
    assigned_account: str
    marketplace_price: str
    marketplace_category: str
    status: ListingStatus
    created_at: datetime
    synced_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("marketplace", mode="before")
    @classmethod
    def _normalize_marketplace(cls, value: object) -> str:
        return normalize_marketplace_name(value, default=DEFAULT_MARKETPLACE)


class ListingUpdate(BaseModel):
    """Partial update - only fields provided will be changed."""

    model_config = ConfigDict(extra="forbid")

    marketplace: str | SkipJsonSchema[None] = Field(
        None,
        description="Target marketplace. Allowed values: g2g, z2u.",
    )
    assigned_account: str | SkipJsonSchema[None] = Field(
        None,
        description="Assigned account identifier. For G2G use profile_id, for Z2U use username.",
    )
    marketplace_price: str | SkipJsonSchema[None] = Field(None, description="Marketplace listing price")
    marketplace_category: str | SkipJsonSchema[None] = Field(
        None,
        description="Marketplace category, for example steam, cs, fortnite, instagram, or tiktok.",
    )
    status: ListingStatus | SkipJsonSchema[None] = Field(None, description="Override status manually")

    @model_validator(mode="before")
    @classmethod
    def _reject_null_values(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value

        null_fields = sorted(key for key, field_value in value.items() if field_value is None)
        if null_fields:
            joined_fields = ", ".join(null_fields)
            raise ValueError(f"These fields do not accept null: {joined_fields}. Omit a field to leave it unchanged.")
        return value

    @field_validator("marketplace", mode="before")
    @classmethod
    def _normalize_marketplace_update(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None
        return normalize_marketplace_name(value)


class ListingsPageOut(BaseModel):
    items: list[ListingOut]
    total: int
    page: int
    page_size: int


class ListingBulkUpdateItem(ListingUpdate):
    id: int = Field(..., ge=1, description="Stable numeric listing id.")


class ListingBulkUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ListingBulkUpdateItem] = Field(..., min_length=1)
