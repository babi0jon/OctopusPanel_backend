from __future__ import annotations

from typing import Any

from app.services.g2g.types import G2GListingData
from app.shared_types import G2G_MARKETPLACE


POSTED_STATUS = "posted"
FAILED_STATUS = "failed"


def build_listing_outcome(
    listing: G2GListingData,
    *,
    status: str,
    reason: str,
    error: str | None = None,
    offer_id: str | None = None,
) -> dict[str, Any]:
    outcome: dict[str, Any] = {
        "listing_id": listing.listing_id,
        "source_item_id": listing.source_item_id,
        "row_number": listing.row_number,
        "status": status,
        "reason": reason,
        "title": listing.title,
        "marketplace": G2G_MARKETPLACE,
        "marketplace_category": listing.marketplace_category,
    }
    if error:
        outcome["error"] = error
    if offer_id:
        outcome["offer_id"] = offer_id
    return outcome
