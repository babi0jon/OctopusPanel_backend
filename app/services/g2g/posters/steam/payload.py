from __future__ import annotations

from typing import Any

from app.services.g2g.posters.steam.attributes import (
    extract_games_count,
    extract_registration_country,
    extract_steam_age,
    map_games_count_to_dropdown_value,
)
from app.services.g2g.posters.steam.constants import (
    BRAND_ID,
    GAMES_OWNED_COLLECTION_ID,
    GAMES_OWNED_DATASET_IDS,
    REGION_COLLECTION_ID,
    SERVICE_ID,
    STEAM_AGE_COLLECTION_ID,
)
from app.services.g2g.session_manager.profile_info import G2GProfileInfo
from app.services.g2g.types import G2GListingData


def build_steam_offer_payload(profile: G2GProfileInfo, listing: G2GListingData) -> dict[str, Any]:
    games_count = extract_games_count(listing.description)
    games_owned_label = map_games_count_to_dropdown_value(games_count)
    games_owned_dataset_id = GAMES_OWNED_DATASET_IDS[games_owned_label]
    steam_age = str(extract_steam_age(listing.description))
    region = extract_registration_country(listing.description)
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
        "delivery_speed": "manual",
        "delivery_method_ids": [],
        "delivery_speed_details": [
            {"min": 1, "max": 2147483647, "delivery_time": 10}
        ],
        "offer_attributes": [
            {"collection_id": GAMES_OWNED_COLLECTION_ID, "dataset_id": games_owned_dataset_id},
            {"collection_id": STEAM_AGE_COLLECTION_ID, "value": steam_age},
            {"collection_id": REGION_COLLECTION_ID, "value": region},
        ],
        "sales_territory_settings": {"settings_type": "global", "countries": []},
        "package_settings": [],
        "external_images_mapping": [],
        "other_pricing": [],
        "wholesale_details": [],
        "other_wholesale_details": [],
    }
