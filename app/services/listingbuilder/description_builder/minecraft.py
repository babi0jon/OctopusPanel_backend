from __future__ import annotations

from random import choice
from typing import Any

from app.services.g2g.posters.minecraft.constants import SERVER_DATASET_IDS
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
        return "PC - Java+Bedrock"
    if has_java:
        return "PC - Java"

    raise ValueError("Minecraft account is not supported for G2G version mapping")


def _build_server(item: dict[str, Any]) -> str:
    if _require_int(item, "minecraft_hypixel_ban") > 0:
        fallback_servers = [server for server in SERVER_DATASET_IDS if server != "Hypixel"]
        return choice(fallback_servers)
    return "Hypixel"


def _build_cape(item: dict[str, Any]) -> str:
    capes_count = max(0, _require_int(item, "minecraft_capes_count"))
    if capes_count >= 5:
        return "5+"
    return str(capes_count)


def build_description(item: dict[str, Any]) -> str:
    edition = _build_edition(item)
    server = _build_server(item)
    cape = _build_cape(item)
    hypixel_banned = _require_int(item, "minecraft_hypixel_ban") > 0
    lines = [
        f"Offer #{item['item_id']}",
        "Minecraft Account Details:",
        f"Edition: {edition}",
        f"Server: {server}",
        f"Cape: {cape}",
        "Rank: UnRanked",
        f"Region: {_require_text(item, 'minecraft_country')}",
        f"Nickname: {_require_text(item, 'minecraft_nickname')}",
        "",
        "Hypixel Details:",
        f"Hypixel Status: {'Banned' if hypixel_banned else 'Available'}",
        f"Hypixel Level: {_require_int(item, 'minecraft_hypixel_level')}",
        f"Achievements: {_require_int(item, 'minecraft_hypixel_achievement')}",
        f"Skyblock Level: {_require_int(item, 'minecraft_hypixel_skyblock_level')}",
        f"Skyblock Net Worth: {_require_int(item, 'minecraft_hypixel_skyblock_net_worth')}",
        "",
    ]
    if hypixel_banned:
        lines.append(f"Hypixel is banned on this account. The account features {edition}.")
    else:
        lines.append(f"The account includes access to {server} and features {edition}.")
    lines.append("For more details or any questions, feel free to contact me!")
    return "\n".join(lines).strip()


__all__ = ["build_description"]
