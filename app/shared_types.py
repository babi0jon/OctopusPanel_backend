from __future__ import annotations

import enum
from dataclasses import dataclass


class MarketplaceName(str, enum.Enum):
    g2g = "g2g"
    z2u = "z2u"


G2G_MARKETPLACE = MarketplaceName.g2g.value
Z2U_MARKETPLACE = MarketplaceName.z2u.value
DEFAULT_MARKETPLACE = G2G_MARKETPLACE
SUPPORTED_MARKETPLACES = frozenset(marketplace.value for marketplace in MarketplaceName)


def _stringify_marketplace(value: object) -> str:
    if isinstance(value, MarketplaceName):
        return value.value
    return str(value or "")


def normalize_marketplace_name(value: object, *, default: str = "") -> str:
    normalized = _stringify_marketplace(value).strip().lower()
    if normalized:
        return normalized
    return _stringify_marketplace(default).strip().lower()


@dataclass(frozen=True)
class MarketplaceListingData:
    listing_id: int
    source_file: str
    row_number: int
    source_item_id: str
    url: str
    title: str
    description: str
    parse_run_id: int
    price: str = ""
    marketplace: str = DEFAULT_MARKETPLACE
    assigned_account: str = ""
    marketplace_price: str = ""
    marketplace_category: str = ""
    minecraft_id: str = ""
    minecraft_nickname: str = ""
    minecraft_nickname_length: int = 0
    minecraft_country: str = ""
    minecraft_java: int = 0
    minecraft_bedrock: int = 0
    minecraft_can_change_nickname: int = 0
    minecraft_next_username_change_at: int = 0
    minecraft_created_at: int = 0
    minecraft_hypixel_rank: str = ""
    minecraft_hypixel_level: int = 0
    minecraft_hypixel_achievement: int = 0
    minecraft_hypixel_last_login: int = 0
    minecraft_hypixel_ban: int = 0
    minecraft_hypixel_ban_reason: str = ""
    minecraft_hypixel_skyblock_level: int = 0
    minecraft_hypixel_skyblock_net_worth: int = 0
    minecraft_hypixel_skyblock_api_enabled: int = 0
    minecraft_dungeons: int = 0
    minecraft_legends: int = 0
    minecraft_capes_count: int = 0
    minecraft_subscription_name: str = ""
    minecraft_subscription_ends: int = 0
    minecraft_subscription_auto_renew: int = 0
    minecraft_email_reset_date: int = 0
    minecraft_minecoins: int = 0
    minecraft_has_paid_license: bool = False


G2GListingData = MarketplaceListingData


__all__ = [
    "DEFAULT_MARKETPLACE",
    "G2GListingData",
    "G2G_MARKETPLACE",
    "MarketplaceName",
    "MarketplaceListingData",
    "SUPPORTED_MARKETPLACES",
    "Z2U_MARKETPLACE",
    "normalize_marketplace_name",
]
