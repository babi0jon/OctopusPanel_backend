from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models import ListingStatus


class ParseRunListingBatchItemOut(BaseModel):
    id: int
    batch_parse_run_id: int
    current_parse_run_id: int
    source_item_id: str
    url: str
    title: str
    description: str
    price: str
    assigned_account: str
    marketplace_price: str
    marketplace_category: str
    status: ListingStatus
    created_at: datetime
    synced_at: datetime


class ParseRunListingsBatchOut(BaseModel):
    parse_run_id: int
    total: int
    items: list[ParseRunListingBatchItemOut]


class PostingValidationIssueOut(BaseModel):
    code: str
    message: str


class PostingValidationItemOut(BaseModel):
    listing_id: int
    source_item_id: str
    title: str
    status: ListingStatus
    assigned_account: str
    marketplace_price: str
    marketplace_category: str
    eligible_for_posting: bool
    ready_to_post: bool
    issues: list[PostingValidationIssueOut] = Field(default_factory=list)


class PostingValidationAccountRowOut(BaseModel):
    username: str
    profile_id: str
    total_listings: int
    ready_listings: int
    invalid_listings: int


class PostingValidationSummaryOut(BaseModel):
    total_listings: int
    eligible_listings: int
    ready_listings: int
    invalid_listings: int
    skipped_listings: int


class PostingValidationResponse(BaseModel):
    parse_run_id: int
    ready_to_post: bool
    message: str
    summary: PostingValidationSummaryOut
    items: list[PostingValidationItemOut]
    account_rows: list[PostingValidationAccountRowOut]


class PostingOutcomeOut(BaseModel):
    model_config = ConfigDict(extra="ignore")

    listing_id: int
    source_item_id: str
    row_number: int
    status: ListingStatus
    reason: str
    title: str
    marketplace_category: str
    error: str | None = None
    offer_id: str | None = None
