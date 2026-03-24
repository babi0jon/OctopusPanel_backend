from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.services.listingbuilder.social_shared import (
    extract_country_from_item,
    extract_country_from_text,
    extract_int_value,
    extract_registration_year_from_title,
)


INSTAGRAM_AGE_BUCKETS = (
    "Less than a month",
    "1 to 3 months",
    "3 to 6 months",
    "6 to 12 months",
    "1 to 3 years",
    "3 to 6 years",
    "More than 6 years",
)
_INSTAGRAM_AGE_BUCKET_PATTERNS = tuple(
    (bucket, re.compile(rf"(?i)\b{re.escape(bucket)}\b")) for bucket in INSTAGRAM_AGE_BUCKETS
)
_INSTAGRAM_YEAR_RE = re.compile(r"\b20\d{2}\b")


@lru_cache(maxsize=1)
def _load_bottom_text() -> str:
    path = Path(__file__).resolve().parents[4] / "config" / "descriptions" / "instagram.txt"
    if not path.exists():
        raise FileNotFoundError(f"Description template not found: {path}")
    return path.read_text(encoding="utf-8").strip()


def _resolve_country(item: dict[str, Any]) -> str | None:
    country = extract_country_from_item(item, "instagram_country")
    if country:
        return country
    return extract_country_from_text(item.get("title"))


def _resolve_account_age_value(title: Any) -> str | None:
    title_text = str(title or "").strip()
    if not title_text:
        return None

    for bucket, pattern in _INSTAGRAM_AGE_BUCKET_PATTERNS:
        if pattern.search(title_text):
            return bucket

    year_match = _INSTAGRAM_YEAR_RE.search(title_text)
    if year_match is not None:
        return year_match.group(0)

    return None


def build_description(item: dict[str, Any]) -> str:
    followers = extract_int_value(item, ["instagram_follower_count", "followers"], default=0)
    following = extract_int_value(item, ["instagram_follow_count", "following"], default=0)
    posts = extract_int_value(item, ["instagram_post_count", "posts"], default=0)
    year = extract_registration_year_from_title(item.get("title"))
    account_age_value = _resolve_account_age_value(item.get("title"))
    country = _resolve_country(item)
    profile_link = str(item.get("accountLink") or item.get("itemLink") or "").strip()

    lines = [
        f"⚡ See this profile {profile_link}" if profile_link else "⚡ See this profile",
        f"⚡ {followers} Followers",
        f"⚡ {following} Following",
        f"⚡ {posts} Posts",
    ]

    if account_age_value:
        lines.append(f"⚡ Account age: {account_age_value}")
    elif year:
        lines.append(f"⚡ Account age: {year}")
    if country:
        lines.append(f"⚡ {country} Registration IP")

    lines.append("⚡ Gender: mix")

    bottom_text = _load_bottom_text()
    if bottom_text:
        lines.append("")
        lines.append(bottom_text)

    return "\n".join(lines).strip()


__all__ = ["build_description"]
