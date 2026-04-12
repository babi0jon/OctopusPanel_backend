from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


RARITY_ORDER = (
    "legendary",
    "epic",
    "superrare",
    "rare",
    "uncommon",
    "common",
)

RARITY_RANKS = {rarity: index for index, rarity in enumerate(RARITY_ORDER)}
NONE_RARITY_RANK = len(RARITY_ORDER)
FORTNITE_COSMETIC_FIELDS = (
    "fortniteSkins",
    "fortnitePickaxe",
    "fortniteDance",
    "fortniteGliders",
)


class FortniteCosmeticSchemaError(ValueError):
    """Raised when Fortnite cosmetics violate the API contract."""


def _format_cosmetic_context(
    *,
    item_id: str | int | None,
    source_name: str | None,
    field_name: str,
    index: int | None = None,
    entry: Any = None,
) -> str:
    context_parts = [f"item_id={item_id!r}"]
    if source_name:
        context_parts.append(f"source={source_name}")
    context_parts.append(f"field={field_name}")
    if index is not None:
        context_parts.append(f"index={index}")
    if isinstance(entry, dict):
        context_parts.append(f"cosmetic_id={entry.get('id')!r}")
        context_parts.append(f"title={entry.get('title')!r}")
    context_parts.append(f"entry={entry!r}")
    return "; ".join(context_parts)


def _raise_cosmetic_schema_error(
    message: str,
    *,
    item_id: str | int | None,
    source_name: str | None,
    field_name: str,
    index: int | None = None,
    entry: Any = None,
) -> None:
    context = _format_cosmetic_context(
        item_id=item_id,
        source_name=source_name,
        field_name=field_name,
        index=index,
        entry=entry,
    )
    raise FortniteCosmeticSchemaError(f"{message}; {context}")


def _extract_cosmetic_rarity(
    entry: Any,
    *,
    item_id: str | int | None,
    source_name: str | None,
    field_name: str,
    index: int | None = None,
) -> str | None:
    if not isinstance(entry, dict):
        _raise_cosmetic_schema_error(
            "Fortnite cosmetic entry must be an object",
            item_id=item_id,
            source_name=source_name,
            field_name=field_name,
            index=index,
            entry=entry,
        )

    rarity = entry.get("rarity")
    if rarity is None:
        return None
    if not isinstance(rarity, str):
        _raise_cosmetic_schema_error(
            "Fortnite cosmetic entry rarity must be a string or null",
            item_id=item_id,
            source_name=source_name,
            field_name=field_name,
            index=index,
            entry=entry,
        )
    if rarity not in RARITY_RANKS:
        _raise_cosmetic_schema_error(
            f"Unsupported Fortnite rarity: {rarity!r}",
            item_id=item_id,
            source_name=source_name,
            field_name=field_name,
            index=index,
            entry=entry,
        )
    return rarity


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


def assert_fortnite_cosmetics_contract(
    entries: Any,
    *,
    item_id: str | int | None,
    field_name: str,
    source_name: str,
) -> None:
    if entries is None:
        return
    if not isinstance(entries, list):
        _raise_cosmetic_schema_error(
            "Fortnite cosmetics field must be a list or null",
            item_id=item_id,
            source_name=source_name,
            field_name=field_name,
            entry=entries,
        )

    for index, entry in enumerate(entries):
        _extract_cosmetic_rarity(
            entry,
            item_id=item_id,
            source_name=source_name,
            field_name=field_name,
            index=index,
        )

        title = entry.get("title")
        if not isinstance(title, str):
            _raise_cosmetic_schema_error(
                "Fortnite cosmetic entry is missing string title",
                item_id=item_id,
                source_name=source_name,
                field_name=field_name,
                index=index,
                entry=entry,
            )


def assert_fortnite_item_cosmetics_contract(
    item: dict[str, Any],
    *,
    item_id: str | int | None,
    source_name: str,
) -> None:
    for field_name in FORTNITE_COSMETIC_FIELDS:
        assert_fortnite_cosmetics_contract(
            item.get(field_name),
            item_id=item_id,
            field_name=field_name,
            source_name=source_name,
        )


def sort_cosmetics(entries: Any) -> list[dict[str, Any]]:
    if not isinstance(entries, list):
        return []

    sortable: list[tuple[int, int, dict[str, Any]]] = []
    for index, entry in enumerate(entries):
        rarity = _extract_cosmetic_rarity(
            entry,
            item_id=None,
            source_name=None,
            field_name="cosmetics",
            index=index,
        )
        rarity_rank = NONE_RARITY_RANK if rarity is None else RARITY_RANKS[rarity]
        sortable.append((rarity_rank, index, entry))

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
    "FORTNITE_COSMETIC_FIELDS",
    "FortniteCosmeticSchemaError",
    "NONE_RARITY_RANK",
    "RARITY_ORDER",
    "RARITY_RANKS",
    "assert_fortnite_cosmetics_contract",
    "assert_fortnite_item_cosmetics_contract",
    "can_change_email",
    "format_change_email_date",
    "get_cosmetic_titles",
    "get_count",
    "get_platform_display",
    "sort_cosmetics",
]
