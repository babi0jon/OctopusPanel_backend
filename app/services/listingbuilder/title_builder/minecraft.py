from __future__ import annotations

from typing import Any

from app.services.listingbuilder.utils import _to_int, build_compact_title


MAX_TITLE_LEN = 128


def _require_int(item: dict[str, Any], field_name: str) -> int:
    parsed_value = _to_int(item[field_name])
    if parsed_value is None:
        raise ValueError(f"Invalid integer value for {field_name!r}")
    return parsed_value


def _build_edition_title(item: dict[str, Any]) -> str:
    has_java = _require_int(item, "minecraft_java") > 0
    has_bedrock = _require_int(item, "minecraft_bedrock") > 0

    if has_java and has_bedrock:
        return "Java and Bedrock edition"
    if has_java:
        return "Java edition"

    raise ValueError("Minecraft account is not supported for title building")


def build_title(item: dict[str, Any]) -> str:
    title_parts = [
        _build_edition_title(item),
        f"Capes x{max(0, _require_int(item, 'minecraft_capes_count'))}",
    ]
    if _require_int(item, "minecraft_hypixel_ban") <= 0:
        title_parts.append(f"Hypixel: Level {_require_int(item, 'minecraft_hypixel_level')}")
    title_parts.append(f"Achievements: {_require_int(item, 'minecraft_hypixel_achievement')}")
    title_parts.append(f"Skyblock Level: {_require_int(item, 'minecraft_hypixel_skyblock_level')}")
    return build_compact_title(" | ".join(title_parts), MAX_TITLE_LEN)


__all__ = ["MAX_TITLE_LEN", "build_title"]
