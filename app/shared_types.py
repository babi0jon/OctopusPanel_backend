from __future__ import annotations

import enum
from dataclasses import dataclass


class MarketplaceName(str, enum.Enum):
    g2g = "g2g"
    z2u = "z2u"


G2G_MARKETPLACE = MarketplaceName.g2g.value
Z2U_MARKETPLACE = MarketplaceName.z2u.value
DEFAULT_MARKETPLACE = G2G_MARKETPLACE
SUPPORTED_MARKETPLACES = frozenset(marketplace.value for marketplace in MarketplaceName)


def _stringify_marketplace(value: object) -> str:
    if isinstance(value, MarketplaceName):
        return value.value
    return str(value or "")


def normalize_marketplace_name(value: object, *, default: str = "") -> str:
    normalized = _stringify_marketplace(value).strip().lower()
    if normalized:
        return normalized
    return _stringify_marketplace(default).strip().lower()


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
    marketplace: str = DEFAULT_MARKETPLACE
    assigned_account: str = ""
    marketplace_price: str = ""
    marketplace_category: str = ""


G2GListingData = MarketplaceListingData


__all__ = [
    "DEFAULT_MARKETPLACE",
    "G2GListingData",
    "G2G_MARKETPLACE",
    "MarketplaceName",
    "MarketplaceListingData",
    "SUPPORTED_MARKETPLACES",
    "Z2U_MARKETPLACE",
    "normalize_marketplace_name",
]
