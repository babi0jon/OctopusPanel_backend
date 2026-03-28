from __future__ import annotations

from typing import Any

from app.services.g2g.posters.roblox.constants import (
    BRAND_ID,
    DEFAULT_DELIVERY_TIME_MINUTES,
    PLATFORM_COLLECTION_ID,
    PLATFORM_DATASET_ID,
    SERVICE_ID,
)
from app.services.g2g.session_manager.profile_info import G2GProfileInfo
from app.services.g2g.types import G2GListingData


def build_roblox_offer_payload(profile: G2GProfileInfo, listing: G2GListingData) -> dict[str, Any]:
    unit_price = float(str(listing.marketplace_price).strip())

    return {
        "seller_id": profile.seller_id,
        "service_id": SERVICE_ID,
        "brand_id": BRAND_ID,
        "offer_type": "public",
        "title": str(listing.title).strip(),
        "description": str(listing.description).strip(),
        "currency": "USD",
        "unit_price": unit_price,
        "qty": 1,
        "min_qty": 1,
        "low_stock_alert_qty": 0,
        "delivery_method_ids": [],
        "delivery_speed": "manual",
        "delivery_speed_details": [
            {
                "min": 1,
                "max": 2147483647,
                "delivery_time": DEFAULT_DELIVERY_TIME_MINUTES,
            }
        ],
        "sales_territory_settings": {"settings_type": "global", "countries": []},
        "package_settings": [],
        "offer_attributes": [
            {
                "collection_id": PLATFORM_COLLECTION_ID,
                "dataset_id": PLATFORM_DATASET_ID,
            }
        ],
        "other_pricing": [],
        "wholesale_details": [],
        "other_wholesale_details": [],
    }
