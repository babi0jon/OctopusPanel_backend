from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


RARITY_ORDER = (
    "exotic",
    "mythic",
    "legendary",
    "epic",
    "superrare",
    "rare",
    "uncommon",
    "common",
)

RARITY_RANKS = {rarity: index for index, rarity in enumerate(RARITY_ORDER)}


def _to_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def get_platform_display(item: dict[str, Any]) -> str:
    platforms = ["PC"]
    if (_to_int(item.get("fortnite_xbox_linkable")) or 0) > 0:
        platforms.append("XBOX")
    if (_to_int(item.get("fortnite_psn_linkable")) or 0) > 0:
        platforms.append("PSN")
    return "/".join(platforms)


def can_change_email(item: dict[str, Any]) -> bool:
    return (_to_int(item.get("fortnite_change_email")) or 0) > 0


def format_change_email_date(item: dict[str, Any]) -> str:
    timestamp = _to_int(item.get("fortnite_next_change_email_date"))
    if timestamp is None or timestamp <= 0:
        if can_change_email(item):
            return "Can change now"
        return "Unknown"
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y-%m-%d")


def get_count(item: dict[str, Any], key: str, fallback: int = 0) -> int:
    value = _to_int(item.get(key))
    if value is None:
        return fallback
    return value


def sort_cosmetics(entries: Any) -> list[dict[str, Any]]:
    if not isinstance(entries, list):
        return []

    sortable: list[tuple[int, int, dict[str, Any]]] = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            continue
        rarity = str(entry.get("rarity") or "").strip().lower()
        if rarity not in RARITY_RANKS:
            raise ValueError(f"Unsupported Fortnite rarity: {entry.get('rarity')!r}")
        sortable.append((RARITY_RANKS[rarity], index, entry))

    sortable.sort(key=lambda item: (item[0], item[1]))
    return [entry for _, _, entry in sortable]


def get_cosmetic_titles(item: dict[str, Any], key: str) -> list[str]:
    titles: list[str] = []
    for entry in sort_cosmetics(item.get(key)):
        title = str(entry.get("title") or "").strip()
        if title:
            titles.append(title)
    return titles


__all__ = [
    "RARITY_ORDER",
    "RARITY_RANKS",
    "can_change_email",
    "format_change_email_date",
    "get_cosmetic_titles",
    "get_count",
    "get_platform_display",
    "sort_cosmetics",
]
