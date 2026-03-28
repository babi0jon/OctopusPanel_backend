from __future__ import annotations

from typing import Any

from app.services.listingbuilder.utils import _to_int


def _require_int(item: dict[str, Any], field_name: str) -> int:
    parsed_value = _to_int(item[field_name])
    if parsed_value is None:
        raise ValueError(f"Invalid integer value for {field_name!r}")
    return parsed_value


def _require_text(item: dict[str, Any], field_name: str) -> str:
    return str(item[field_name]).strip()


def _build_edition(item: dict[str, Any]) -> str:
    has_java = _require_int(item, "minecraft_java") > 0
    has_bedrock = _require_int(item, "minecraft_bedrock") > 0

    if has_java and has_bedrock:
        return "Java and Bedrock edition"
    if has_java:
        return "Java edition"
    if has_bedrock:
        return "Bedrock edition"

    raise ValueError("Minecraft account has neither Java nor Bedrock edition")


def build_description(item: dict[str, Any]) -> str:
    edition = _build_edition(item)
    lines = [
        f"Offer #{item['item_id']}",
        "Minecraft Account Details:",
        f"Edition: {edition}",
        f"Region: {_require_text(item, 'minecraft_country')}",
        f"Nickname: {_require_text(item, 'minecraft_nickname')}",
        "",
        "Hypixel Details:",
        f"Hypixel Level: {_require_int(item, 'minecraft_hypixel_level')}",
        f"Achievements: {_require_int(item, 'minecraft_hypixel_achievement')}",
        f"Skyblock Level: {_require_int(item, 'minecraft_hypixel_skyblock_level')}",
        f"Skyblock Net Worth: {_require_int(item, 'minecraft_hypixel_skyblock_net_worth')}",
        f"Rank: {_require_text(item, 'minecraft_hypixel_rank')}",
        "",
        f"The account includes access to Hypixel and features {edition}. For more details or any questions, feel free to contact me!",
    ]
    return "\n".join(lines).strip()


__all__ = ["build_description"]
