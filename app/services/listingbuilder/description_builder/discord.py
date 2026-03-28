from __future__ import annotations

from typing import Any


def build_description(item: dict[str, Any]) -> str:
    important_values = [
        item.get("discordAccountConditionLabel") or item.get("discord_condition"),
        item.get("discordLocaleTitle") or item.get("discord_locale"),
        item.get("discordNitroType") or item.get("discord_nitro_type"),
        item.get("discord_available_boosts"),
        item.get("discord_admin_servers_count"),
        item.get("discord_admin_members_count"),
        item.get("discord_billing"),
        item.get("discord_gifts"),
        item.get("discord_verified"),
        item.get("discord_register_date"),
        item.get("discord_nitro_end_date"),
    ]
    return "\n".join(str(value).strip() for value in important_values if str(value).strip())


__all__ = ["build_description"]
