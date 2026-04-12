"""Pydantic schemas for G2G post and cleanup operations."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CleanupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: str | None = Field(
        None,
        description="Configured G2G profile identifier to clean up. Omit to process all configured profiles from data/profile-info.txt.",
    )
    delete_all: bool = Field(
        False,
        description="If True, delete all live G2G offers without checking LOLZ state.",
    )
    monitor: bool = Field(
        False,
        description="If True, rerun selective stale-item cleanup every hour. Cannot be combined with delete_all.",
    )


class PostRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parse_run_id: int = Field(
        ...,
        ge=1,
        description="Parse run identifier whose assigned G2G listings should be posted.",
    )


class G2GConfiguredProfileOut(BaseModel):
    username: str
    profile_id: str
    proxy: str
    status: str
    has_proxy: bool


class G2GCookieLoadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(..., min_length=1)
    profile_id: str = Field(..., min_length=1, description="Configured G2G profile identifier.")
    proxy: str | None = Field(default=None)
    status: str = Field(..., min_length=1)
    cookies: list[dict[str, Any]] = Field(..., min_length=1)


class G2GProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: str = Field(..., min_length=1, description="Configured G2G profile identifier.")
    proxy: str | None = Field(default=None)
    cookies: list[dict[str, Any]] | None = Field(default=None)


class G2GCookieLoadResponse(BaseModel):
    username: str
    profile_id: str
    status: str
    has_proxy: bool
    cookie_path: str
    created_profile: bool
