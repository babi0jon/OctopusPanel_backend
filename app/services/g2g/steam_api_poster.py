from __future__ import annotations

from typing import Any

from app.services.g2g.session_manager.profile_info import G2GProfileInfo
from app.services.g2g.session_manager.session import G2GSession
from app.services.g2g.steam_attributes import (
    extract_games_count,
    extract_registration_country,
    extract_steam_age,
    map_games_count_to_dropdown_value,
)
from app.services.g2g.types import G2GListingData


SERVICE_ID = "f6a1aba5-473a-4044-836a-8968bbab16d7"
BRAND_ID = "lgc_game_20647"
GAMES_OWNED_COLLECTION_ID = "b7811700"
STEAM_AGE_COLLECTION_ID = "33e42e40"
REGION_COLLECTION_ID = "294cea68"
GAMES_OWNED_DATASET_IDS = {
    "200+": "54022034",
    "150+": "e2445303",
    "100+": "b8ce505f",
    "70+": "9ee71fcc",
    "50+": "5c736c73",
    "30+": "4ff36a9d",
    "10+": "759a34c4",
    "5+": "350d9920",
    "4 or below": "a5be43d2",
}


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


async def create_steam_offer(
    session: G2GSession,
    profile: G2GProfileInfo,
    listing: G2GListingData,
) -> str:
    response = await session.post("/offer?v=v2", json=build_steam_offer_payload(profile, listing))
    response.raise_for_status()

    data = response.json()
    payload = data.get("payload") if isinstance(data, dict) else None
    offer_id = str(payload.get("offer_id") or "").strip() if isinstance(payload, dict) else ""
    if not offer_id:
        raise RuntimeError(f"G2G offer create response did not include offer_id: {data!r}")
    return offer_id
