from __future__ import annotations

from typing import Any

from app.services.listingbuilder import build_marketplace_price
from app.services.lolz.scrapers.base_scraper import BaseScraper
from app.shared_types import Z2U_MARKETPLACE


MAX_TITLE_LEN = 128


def _compact_text(value: Any, max_len: int | None = None) -> str:
    text = " ".join(str(value or "").split()).strip()
    if max_len is None or len(text) <= max_len:
        return text
    return text[:max_len].rstrip()


class TiktokScraper(BaseScraper):
    target_marketplace = Z2U_MARKETPLACE
    search_path = "/tiktok"
    builder_category = "tiktok"
    log_label = "TikTok accounts"

    def _build_listing_row(self, item_id: str, item: dict[str, Any], markup: float) -> dict[str, Any]:
        usd_price, listing_url, detailed_item_data = self._load_item_details(item_id)
        listing_item = self._merge_listing_item(item, detailed_item_data)

        title = _compact_text(listing_item.get("title"), MAX_TITLE_LEN)
        if not title:
            title = f"TikTok account {item_id}"

        return {
            "source_item_id": item_id,
            "url": listing_url,
            "title": title,
            "description": _compact_text(listing_item.get("description")),
            "price": usd_price,
            "assigned_account": "",
            "marketplace": self.target_marketplace,
            "marketplace_price": build_marketplace_price(usd_price, markup),
            "marketplace_category": self.builder_category,
        }
