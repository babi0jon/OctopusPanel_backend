from __future__ import annotations

from typing import Any

from app.services.listingbuilder import build_description, build_marketplace_price, build_title
from app.services.listingbuilder.utils import _to_int
from app.services.lolz.scrapers.base_scraper import BaseScraper


def _to_int_value(value: Any) -> int:
    parsed_value = _to_int(value)
    return 0 if parsed_value is None else parsed_value


def _build_minecraft_fields(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "minecraft_id": str(item.get("minecraft_id") or "").strip(),
        "minecraft_nickname": str(item.get("minecraft_nickname") or "").strip(),
        "minecraft_nickname_length": _to_int_value(item.get("minecraft_nickname_length")),
        "minecraft_country": str(item.get("minecraft_country") or "").strip(),
        "minecraft_java": _to_int_value(item.get("minecraft_java")),
        "minecraft_bedrock": _to_int_value(item.get("minecraft_bedrock")),
        "minecraft_can_change_nickname": _to_int_value(item.get("minecraft_can_change_nickname")),
        "minecraft_next_username_change_at": _to_int_value(item.get("minecraft_next_username_change_at")),
        "minecraft_created_at": _to_int_value(item.get("minecraft_created_at")),
        "minecraft_hypixel_rank": str(item.get("minecraft_hypixel_rank") or "").strip(),
        "minecraft_hypixel_level": _to_int_value(item.get("minecraft_hypixel_level")),
        "minecraft_hypixel_achievement": _to_int_value(item.get("minecraft_hypixel_achievement")),
        "minecraft_hypixel_last_login": _to_int_value(item.get("minecraft_hypixel_last_login")),
        "minecraft_hypixel_ban": _to_int_value(item.get("minecraft_hypixel_ban")),
        "minecraft_hypixel_ban_reason": str(item.get("minecraft_hypixel_ban_reason") or "").strip(),
        "minecraft_hypixel_skyblock_level": _to_int_value(item.get("minecraft_hypixel_skyblock_level")),
        "minecraft_hypixel_skyblock_net_worth": _to_int_value(item.get("minecraft_hypixel_skyblock_net_worth")),
        "minecraft_hypixel_skyblock_api_enabled": _to_int_value(item.get("minecraft_hypixel_skyblock_api_enabled")),
        "minecraft_dungeons": _to_int_value(item.get("minecraft_dungeons")),
        "minecraft_legends": _to_int_value(item.get("minecraft_legends")),
        "minecraft_capes_count": _to_int_value(item.get("minecraft_capes_count")),
        "minecraft_subscription_name": str(item.get("minecraft_subscription_name") or "").strip(),
        "minecraft_subscription_ends": _to_int_value(item.get("minecraft_subscription_ends")),
        "minecraft_subscription_auto_renew": _to_int_value(item.get("minecraft_subscription_auto_renew")),
        "minecraft_email_reset_date": _to_int_value(item.get("minecraft_email_reset_date")),
        "minecraft_minecoins": _to_int_value(item.get("minecraft_minecoins")),
        "minecraft_has_paid_license": bool(item.get("minecraftHasPaidLicense")),
    }


class MinecraftScraper(BaseScraper):
    search_path = "/minecraft"
    builder_category = "minecraft"
    log_label = "Minecraft accounts"

    @staticmethod
    def _is_supported_market_item(item: dict[str, Any]) -> bool:
        return _to_int_value(item.get("minecraft_java")) > 0

    def _should_skip_item(self, item_id: str, item: dict[str, Any]) -> bool:
        if self._is_supported_market_item(item):
            return False
        self.logger.info(
            "Skipping unsupported Minecraft item: item_id=%s minecraft_java=%s "
            "minecraft_bedrock=%s minecraft_subscription_name=%r minecraftHasPaidLicense=%s",
            item_id,
            item.get("minecraft_java"),
            item.get("minecraft_bedrock"),
            str(item.get("minecraft_subscription_name") or "").strip(),
            item.get("minecraftHasPaidLicense"),
        )
        return True

    def _build_listing_row(
        self,
        item_id: str,
        item: dict[str, Any],
        markup: float,
    ) -> dict[str, Any]:
        usd_price, listing_url, detailed_item_data = self._load_item_details(item_id)
        listing_item = self._merge_listing_item(item, detailed_item_data)
        listing_item["itemLink"] = listing_url
        minecraft_fields = _build_minecraft_fields(listing_item)
        normalized_item = dict(listing_item)
        normalized_item.update(minecraft_fields)
        row = {
            "source_item_id": item_id,
            "url": listing_url,
            "title": build_title(normalized_item, category_name=self.builder_category),
            "description": build_description(normalized_item, category_name=self.builder_category),
            "price": usd_price,
            "assigned_account": "",
            "marketplace_price": build_marketplace_price(usd_price, markup),
            "marketplace_category": self.builder_category,
        }
        row.update(minecraft_fields)
        return row
