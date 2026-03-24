from __future__ import annotations

from typing import Any, NamedTuple

from app.services.listingbuilder.utils import _to_float, _to_int


class GameEntry(NamedTuple):
    title: str
    playtime_hours_float: float
    playtime_hours_int: int


def resolve_steam_games_count(item: dict[str, Any]) -> int | None:
    total_game_count = _to_int(item.get("steam_game_count"))
    if total_game_count is not None and total_game_count >= 0:
        return total_game_count

    full_games = item.get("steam_full_games")
    if isinstance(full_games, dict):
        full_games_total = _to_int(full_games.get("total"))
        if full_games_total is not None and full_games_total >= 0:
            return full_games_total

    return None


def extract_game_entries(item: dict[str, Any]) -> list[GameEntry]:
    full_games = item.get("steam_full_games")
    if not isinstance(full_games, dict):
        return []

    games = full_games.get("list")
    if not isinstance(games, dict):
        return []

    entries: list[GameEntry] = []
    for game in games.values():
        if not isinstance(game, dict):
            continue

        raw_title = str(game.get("title") or "").strip()
        if not raw_title:
            continue

        hours_raw = _to_float(game.get("playtime_forever"))
        if hours_raw is None or hours_raw < 0:
            hours_raw = 0.0

        entries.append(
            GameEntry(
                title=" ".join(raw_title.split()),
                playtime_hours_float=round(hours_raw, 2),
                playtime_hours_int=int(hours_raw),
            )
        )

    entries.sort(key=lambda entry: entry.playtime_hours_float, reverse=True)
    return entries
