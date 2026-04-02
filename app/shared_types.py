from __future__ import annotations

from dataclasses import dataclass


G2G_MARKETPLACE = "g2g"


@dataclass(frozen=True)
class MarketplaceListingData:
    listing_id: int
    source_file: str
    row_number: int
    source_item_id: str
    url: str
    title: str
    description: str
    parse_run_id: int
    price: str = ""
    assigned_account: str = ""
    marketplace_price: str = ""
    marketplace_category: str = ""


G2GListingData = MarketplaceListingData


__all__ = [
    "G2GListingData",
    "G2G_MARKETPLACE",
    "MarketplaceListingData",
]
