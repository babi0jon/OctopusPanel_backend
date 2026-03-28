from __future__ import annotations

from typing import Any

from app.services.g2g.posters.fortnite.constants import (
    BRAND_ID,
    DEFAULT_DELIVERY_TIME_MINUTES,
    EMOTES_COLLECTION_ID,
    GLIDERS_COLLECTION_ID,
    OUTFITS_COLLECTION_ID,
    PICKAXES_COLLECTION_ID,
    RANK_COLLECTION_ID,
    SERVICE_ID,
)
from app.services.g2g.session_manager.profile_info import G2GProfileInfo
from app.services.g2g.types import G2GListingData


def build_fortnite_offer_payload(profile: G2GProfileInfo, listing: G2GListingData) -> dict[str, Any]:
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
                "collection_id": RANK_COLLECTION_ID,
                "dataset_id": "{{FORTNITE_RANK_DATASET_ID}}",
            },
            {
                "collection_id": OUTFITS_COLLECTION_ID,
                "dataset_id": "{{FORTNITE_OUTFITS_DATASET_ID}}",
            },
            {
                "collection_id": PICKAXES_COLLECTION_ID,
                "dataset_id": "{{FORTNITE_PICKAXES_DATASET_ID}}",
            },
            {
                "collection_id": GLIDERS_COLLECTION_ID,
                "value": "{{FORTNITE_GLIDERS_COUNT}}",
            },
            {
                "collection_id": EMOTES_COLLECTION_ID,
                "value": "{{FORTNITE_EMOTES_COUNT}}",
            },
        ],
        "external_images_mapping": [
            {
                "image_name": "Skins",
                "image_url": "{{FORTNITE_SKINS_IMAGE_URL}}",
            },
            {
                "image_name": "Pickaxes",
                "image_url": "{{FORTNITE_PICKAXES_IMAGE_URL}}",
            },
            {
                "image_name": "Dances",
                "image_url": "{{FORTNITE_DANCES_IMAGE_URL}}",
            },
            {
                "image_name": "Gliders",
                "image_url": "{{FORTNITE_GLIDERS_IMAGE_URL}}",
            },
        ],
        "other_pricing": [],
        "wholesale_details": [],
        "other_wholesale_details": [],
    }
