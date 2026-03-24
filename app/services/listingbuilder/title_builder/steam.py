from __future__ import annotations

from typing import Any

from app.services.listingbuilder.steam_shared import extract_game_entries, resolve_steam_games_count
from app.services.listingbuilder.utils import (
    _format_amount,
    _title_currency_suffix,
    _to_float,
    _to_int,
    build_compact_title,
)


MAX_TITLE_LEN = 128


def _build_games_value_token(item: dict[str, Any]) -> str | None:
    currency_code = str(item.get("price_currency") or "").strip().lower()
    field_by_currency = {
        "usd": "steam_total_games_usd",
        "rub": "steam_total_games_rub",
        "eur": "steam_total_games_eur",
        "gbp": "steam_total_games_gbp",
    }

    candidate_fields: list[str] = []
    prioritized_field = field_by_currency.get(currency_code)
    if prioritized_field:
        candidate_fields.append(prioritized_field)
    candidate_fields.extend(
        [
            "steam_total_games",
            "steam_total_games_rub",
            "steam_total_games_usd",
            "steam_total_games_eur",
            "steam_total_games_gbp",
        ]
    )

    seen_fields: set[str] = set()
    value: float | None = None
    for field_name in candidate_fields:
        if field_name in seen_fields:
            continue
        seen_fields.add(field_name)
        parsed_value = _to_float(item.get(field_name))
        if parsed_value is None or parsed_value <= 0:
            continue
        value = parsed_value
        break

    if value is None:
        return None

    suffix = _title_currency_suffix(item.get("price_currency"))
    if not suffix:
        return None

    return f"[{_format_amount(value)}{suffix}]"


def _build_game_chunk(game_title: str, playtime_hours: int | None) -> str:
    if playtime_hours is None:
        return game_title
    return f"{game_title} [{playtime_hours}h]"


def build_title(item: dict[str, Any]) -> str:
    parts: list[str] = []

    games_value_token = _build_games_value_token(item)
    games_count = resolve_steam_games_count(item)

    if games_count is not None:
        games_label = f"{games_count} Games"
        if games_value_token is not None:
            games_label = f"{games_label} {games_value_token}"
        parts.append(games_label)
    elif games_value_token is not None:
        parts.append(f"Games {games_value_token}")

    level = _to_int(item.get("steam_level"))
    if level is not None:
        parts.append(f"{level} LVL Steam")

    title = " ▲ ".join(parts)

    for entry in extract_game_entries(item):
        game_chunk = _build_game_chunk(entry.title, entry.playtime_hours_int)
        candidate = f"{title} ▲ {game_chunk}" if title else game_chunk
        if len(candidate) > MAX_TITLE_LEN:
            break
        title = candidate

    if title:
        return title

    return build_compact_title(item.get("title"), MAX_TITLE_LEN)


__all__ = ["MAX_TITLE_LEN", "_build_game_chunk", "build_title"]
