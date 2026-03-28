from __future__ import annotations

from app.services.lolz.scrapers.base_scraper import BaseScraper
from app.shared_types import Z2U_MARKETPLACE


DISCORD_IMPORTANT_FIELDS = (
    "discord_verified",
    "discord_condition",
    "discordAccountConditionLabel",
    "discord_locale",
    "discordLocaleTitle",
    "discord_nitro_type",
    "discordNitroType",
    "discord_available_boosts",
    "discord_admin_servers_count",
    "discord_admin_members_count",
    "discord_billing",
    "discord_gifts",
    "discord_register_date",
    "discord_nitro_end_date",
)


class DiscordScraper(BaseScraper):
    target_marketplace = Z2U_MARKETPLACE
    search_path = "/discord"
    builder_category = "discord"
    log_label = "Discord accounts"
