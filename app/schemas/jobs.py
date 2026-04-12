"""Pydantic schemas for async job responses."""
from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field

from app.schemas.posting import PostingOutcomeOut


class JobType(str, Enum):
    lolz_parse = "lolz_parse"
    g2g_cleanup = "g2g_cleanup"
    g2g_post = "g2g_post"


class JobState(str, Enum):
    queued = "queued"
    in_progress = "in_progress"
    complete = "complete"
    failed = "failed"
    not_found = "not_found"


class JobEnqueuedResponse(BaseModel):
    job_id: str
    job_type: JobType
    message: str


class ParseJobResult(BaseModel):
    parse_run_id: int
    new_items: int
    rows: int


class G2GPostJobResult(BaseModel):
    parse_run_id: int
    source_file: str
    total_listings: int
    posted_listings: int
    failed_missing_profile: int
    failed_listings: int
    profiles_used: int
    profile_ids: list[str] = Field(default_factory=list)
    listing_outcomes: list[PostingOutcomeOut] = Field(default_factory=list)


class G2GCleanupAccountRow(BaseModel):
    username: str
    profile_id: str
    checked: int
    kept: int
    deleted: int
    failed_deletions: int
    status: str
    error: str | None = None


class G2GCleanupJobResult(BaseModel):
    profiles_processed: int
    profiles_failed: int
    checked: int
    kept: int
    deleted: int
    failed_deletions: int
    next_run_at: datetime | None = None
    errors: list[str] = Field(default_factory=list)
    account_rows: list[G2GCleanupAccountRow] = Field(default_factory=list)


JobResult = ParseJobResult | G2GPostJobResult | G2GCleanupJobResult


class JobStatusResponse(BaseModel):
    job_id: str
    job_type: JobType | None = None
    status: JobState
    result: JobResult | None = None
    error: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


class ActiveJobResponse(BaseModel):
    job_id: str | None = None
    job_type: JobType
    status: JobState
    started_at: datetime | None = None
