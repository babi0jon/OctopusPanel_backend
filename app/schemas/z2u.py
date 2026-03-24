"""Pydantic schemas for Z2U posting operations."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Z2UPostRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parse_run_id: int = Field(
        ...,
        ge=1,
        description="Parse run identifier whose assigned Z2U listings should be posted.",
    )


class Z2UCleanupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str | None = Field(
        None,
        description="Configured Z2U username to clean up. Omit to process all configured usernames from data/profile-info.txt.",
    )
    delete_all: bool = Field(
        False,
        description="If True, delete all live Z2U offers without checking LOLZ state.",
    )
    interval_sec: int | None = Field(
        None,
        ge=60,
        description="Global recurring cleanup interval in seconds. Used only when delete_all is false.",
    )


class Z2UCleanupSettingsOut(BaseModel):
    enabled: bool
    interval_sec: int
    last_job_id: str | None
    next_run_at: datetime | None


class Z2UConfiguredProfileOut(BaseModel):
    username: str
    status: str
    has_cookie_file: bool
    session_alive: bool | None
    last_check_at: datetime | None
    last_ok_at: datetime | None
    last_error: str | None


class Z2UCookieLoadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(..., min_length=1)
    status: str = Field(..., min_length=1)
    cookies: list[dict[str, Any]] = Field(..., min_length=1)


class Z2UCookieLoadResponse(BaseModel):
    username: str
    status: str
    cookie_path: str
    created_profile: bool
