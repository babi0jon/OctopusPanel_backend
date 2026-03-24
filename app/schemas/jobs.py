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
    z2u_cleanup = "z2u_cleanup"
    z2u_post = "z2u_post"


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
    marketplace: str
    source_file: str
    total_listings: int
    posted_listings: int
    failed_missing_g2g_category: int
    failed_unknown_g2g_category: int
    failed_unimplemented_g2g_category: int
    failed_missing_profile: int
    failed_listings: int
    profiles_used: int
    profile_ids: list[str] = Field(default_factory=list)
    listing_outcomes: list[PostingOutcomeOut] = Field(default_factory=list)


class Z2UPostJobResult(BaseModel):
    parse_run_id: int
    marketplace: str
    source_file: str
    total_listings: int
    posted_listings: int
    failed_missing_z2u_category: int
    failed_unknown_z2u_category: int
    failed_listings: int
    usernames_used: int
    usernames: list[str] = Field(default_factory=list)
    listing_outcomes: list[PostingOutcomeOut] = Field(default_factory=list)


class Z2UCleanupJobResult(BaseModel):
    profiles_processed: int
    profiles_failed: int
    total_offers_seen: int
    offers_with_parsed_item_id: int
    offers_marked_for_removal: int
    offers_deleted: int
    offers_delete_failed: int
    offers_kept: int
    offers_skipped_parse_error: int
    offers_skipped_lolz_error: int
    offers_scanned: int
    offers_removed: int
    db_rows_deleted: int
    errors: list[str] = Field(default_factory=list)


class G2GCleanupJobResult(BaseModel):
    profiles_processed: int
    profiles_failed: int
    total_offers_seen: int
    offers_with_parsed_item_id: int
    offers_marked_for_removal: int
    offers_deleted: int
    offers_delete_failed: int
    offers_kept: int
    offers_skipped_parse_error: int
    offers_skipped_lolz_error: int
    offers_scanned: int
    offers_removed: int
    db_rows_deleted: int
    offers_skipped_no_item_id: int
    offers_skipped_g2g_error: int
    errors: list[str] = Field(default_factory=list)


JobResult = ParseJobResult | G2GPostJobResult | G2GCleanupJobResult | Z2UPostJobResult | Z2UCleanupJobResult


class JobStatusResponse(BaseModel):
    job_id: str
    job_type: JobType | None = None
    status: JobState
    result: JobResult | None = None
    error: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
