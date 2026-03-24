from __future__ import annotations

from typing import Any

from app.services.listingbuilder.social_shared import (
    extract_country_from_item,
    extract_country_from_text,
    extract_int_value,
    extract_lolz_item_id_from_url,
    extract_offer_id,
    extract_registration_year_from_title,
)


def _resolve_country(item: dict[str, Any]) -> str | None:
    country = extract_country_from_item(item, "instagram_country")
    if country:
        return country
    return extract_country_from_text(item.get("title"))


def build_title(item: dict[str, Any]) -> str:
    year = extract_registration_year_from_title(item.get("title"))
    country = _resolve_country(item)
    followers = extract_int_value(item, ["instagram_follower_count", "followers"], default=0)
    following = extract_int_value(item, ["instagram_follow_count", "following"], default=0)
    posts = extract_int_value(item, ["instagram_post_count", "posts"], default=0)
    offer_id = extract_lolz_item_id_from_url(item.get("itemLink")) or extract_offer_id(
        item,
        ["source_item_id", "item_id", "instagram_item_id"],
    )

    parts: list[str] = []
    if country and year:
        parts.append(f"{country}, Registration {year}")
    elif country:
        parts.append(country)
    elif year:
        parts.append(f"Registration {year}")

    parts.extend(
        [
            f"{followers} Followers",
            f"{following} Following",
            f"{posts} Posts",
        ]
    )

    delivery_suffix = "Fast delivery"
    if offer_id:
        delivery_suffix += f" [Offer ID:{offer_id}]"
    parts.append(delivery_suffix)
    return " | ".join(parts)


__all__ = ["build_title"]
