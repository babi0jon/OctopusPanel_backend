from __future__ import annotations

from typing import Any

from . import cs, discord, fortnite, instagram, minecraft, roblox, steam


_TITLE_BUILDERS = {
    "steam": steam.build_title,
    "fortnite": fortnite.build_title,
    "cs": cs.build_title,
    "instagram": instagram.build_title,
    "discord": discord.build_title,
    "roblox": roblox.build_title,
    "minecraft": minecraft.build_title,
}


def build_title_for_category(category_name: str, item: dict[str, Any]) -> str:
    normalized_category_name = str(category_name or "").strip().lower()
    builder = _TITLE_BUILDERS.get(normalized_category_name)
    if builder is None:
        raise ValueError(f"Unsupported title builder category: {category_name!r}")
    return builder(item)


__all__ = ["build_title_for_category"]
