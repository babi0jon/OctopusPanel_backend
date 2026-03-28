from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


MAX_TITLE_LEN = 128
MAX_TITLE_GAMES = 3


def build_title(item: dict[str, Any]) -> str:
    registration_year = datetime.fromtimestamp(
        int(item["roblox_register_date"]),
        tz=timezone.utc,
    ).year
    total_robux = int(item["roblox_robux"])
    title = f"(REGISTRATION:{registration_year}) {total_robux:,} Rbx"

    donations = sorted(
        item["robloxGameDonations"],
        key=lambda entry: int(entry["amount"]),
        reverse=True,
    )
    for entry in donations[:MAX_TITLE_GAMES]:
        game_title = str(entry["title"])
        amount = int(entry["amount"])
        candidate = f"{title} | {game_title}({amount} R)"
        if len(candidate) > MAX_TITLE_LEN:
            break
        title = candidate

    return title


__all__ = ["MAX_TITLE_LEN", "MAX_TITLE_GAMES", "build_title"]
