from __future__ import annotations

from typing import Any

from . import cs, discord, fortnite, instagram, minecraft, roblox, steam


_DESCRIPTION_BUILDERS = {
    "steam": steam.build_description,
    "fortnite": fortnite.build_description,
    "cs": cs.build_description,
    "instagram": instagram.build_description,
    "discord": discord.build_description,
    "roblox": roblox.build_description,
    "minecraft": minecraft.build_description,
}


def build_description_for_category(category_name: str, item: dict[str, Any]) -> str:
    normalized_category_name = str(category_name or "").strip().lower()
    builder = _DESCRIPTION_BUILDERS.get(normalized_category_name)
    if builder is None:
        raise ValueError(f"Unsupported description builder category: {category_name!r}")
    return builder(item)


__all__ = ["build_description_for_category"]
