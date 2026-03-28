from __future__ import annotations

from typing import Any

from app.services.g2g.posters.minecraft.attributes import resolve_minecraft_selections
from app.services.g2g.posters.minecraft.constants import (
    BRAND_ID,
    CAPE_COLLECTION_ID,
    CAPE_DATASET_IDS,
    DEFAULT_DELIVERY_TIME_MINUTES,
    RANK_COLLECTION_ID,
    RANK_DATASET_IDS,
    SERVER_COLLECTION_ID,
    SERVER_DATASET_IDS,
    SERVICE_ID,
    VERSION_COLLECTION_ID,
    VERSION_DATASET_IDS,
)
from app.services.g2g.session_manager.profile_info import G2GProfileInfo
from app.services.g2g.types import G2GListingData


def build_minecraft_offer_payload(profile: G2GProfileInfo, listing: G2GListingData) -> dict[str, Any]:
    selections = resolve_minecraft_selections(listing)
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
                "collection_id": VERSION_COLLECTION_ID,
                "dataset_id": VERSION_DATASET_IDS[selections.version],
            },
            {
                "collection_id": SERVER_COLLECTION_ID,
                "dataset_id": SERVER_DATASET_IDS[selections.server],
            },
            {
                "collection_id": RANK_COLLECTION_ID,
                "dataset_id": RANK_DATASET_IDS[selections.rank],
            },
            {
                "collection_id": CAPE_COLLECTION_ID,
                "dataset_id": CAPE_DATASET_IDS[selections.cape],
            },
        ],
        "external_images_mapping": [],
        "other_pricing": [],
        "wholesale_details": [],
        "other_wholesale_details": [],
    }
