from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ParseRunAssignmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit_per_account: int = Field(
        ...,
        ge=1,
        description="Maximum number of listings to assign to each configured account when multiple accounts exist.",
    )


class ParseRunAssignmentOut(BaseModel):
    parse_run_id: int
    limit_per_account: int
    total_listings: int
    assigned_listings: int
    unassigned_listings: int
    accounts_available: int
    accounts_used: int
