from __future__ import annotations

import json
import re
from typing import Any

from app.services.dropbox_imguploader.main import IMAGES_DIR
from app.services.g2g.posters.fortnite.constants import (
    BRAND_ID,
    DEFAULT_DELIVERY_TIME_MINUTES,
    EMOTES_COLLECTION_ID,
    GLIDERS_COLLECTION_ID,
    OUTFITS_DATASET_IDS,
    OUTFITS_COLLECTION_ID,
    PICKAXES_DATASET_IDS,
    PICKAXES_COLLECTION_ID,
    RANK_DATASET_IDS,
    RANK_COLLECTION_ID,
    SERVICE_ID,
)
from app.services.g2g.session_manager.profile_info import G2GProfileInfo
from app.services.g2g.types import G2GListingData


COUNTS_RE = re.compile(
    r"(?im)^PickAxes\s*-\s*(\d+)\s*,\s*Emotes\s*-\s*(\d+)\s*,\s*Skins\s*-\s*(\d+)\s*,\s*Gliders\s*-\s*(\d+)\s*$"
)


def _load_external_images_mapping(item_id: str) -> list[dict[str, str]]:
    image_map_path = IMAGES_DIR / f"{item_id}.json"
    try:
        image_map = json.loads(image_map_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeError(f"Dropbox image map not found for Fortnite item {item_id}") from exc

    if not isinstance(image_map, dict):
        raise RuntimeError(f"Dropbox image map must be an object for Fortnite item {item_id}")

    external_images_mapping: list[dict[str, str]] = []
    for image_name in ("Skins", "Pickaxes", "Dances", "Gliders"):
        image_url = image_map.get(image_name)
        if not isinstance(image_url, str) or not image_url.strip():
            raise RuntimeError(
                f"Dropbox image map missing image URL for Fortnite item {item_id}: {image_name}"
            )
        external_images_mapping.append(
            {
                "image_name": image_name,
                "image_url": image_url.strip(),
            }
        )
    return external_images_mapping


def _bucket(count: int, thresholds: tuple[tuple[int, str], ...]) -> str:
    for minimum, label in thresholds:
        if count >= minimum:
            return label
    return "9 or below"


def build_fortnite_offer_payload(profile: G2GProfileInfo, listing: G2GListingData) -> dict[str, Any]:
    item_id = str(listing.source_item_id).strip()
    description = str(listing.description).strip()
    unit_price = float(str(listing.marketplace_price).strip())
    counts_match = COUNTS_RE.search(description)
    if counts_match is None:
        raise ValueError(
            "Fortnite description must contain: PickAxes - N, Emotes - N, Skins - N, Gliders - N"
        )
    pickaxes, emotes, skins, gliders = (int(value) for value in counts_match.groups())
    outfits_bucket = _bucket(
        skins,
        ((1000, "1000+"), (700, "700+"), (500, "500+"), (300, "300+"), (100, "100+"), (50, "50+"), (30, "30+"), (10, "10+")),
    )
    pickaxes_bucket = _bucket(
        pickaxes,
        ((500, "500+"), (300, "300+"), (100, "100+"), (70, "70+"), (50, "50+"), (30, "30+"), (10, "10+")),
    )

    return {
        "seller_id": profile.seller_id,
        "service_id": SERVICE_ID,
        "brand_id": BRAND_ID,
        "offer_type": "public",
        "title": str(listing.title).strip(),
        "description": description,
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
                "dataset_id": RANK_DATASET_IDS["UnRanked"],
            },
            {
                "collection_id": OUTFITS_COLLECTION_ID,
                "dataset_id": OUTFITS_DATASET_IDS[outfits_bucket],
            },
            {
                "collection_id": PICKAXES_COLLECTION_ID,
                "dataset_id": PICKAXES_DATASET_IDS[pickaxes_bucket],
            },
            {
                "collection_id": GLIDERS_COLLECTION_ID,
                "value": str(gliders),
            },
            {
                "collection_id": EMOTES_COLLECTION_ID,
                "value": str(emotes),
            },
        ],
        "external_images_mapping": _load_external_images_mapping(item_id),
        "other_pricing": [],
        "wholesale_details": [],
        "other_wholesale_details": [],
    }
