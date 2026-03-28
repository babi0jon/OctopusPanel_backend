from __future__ import annotations

from typing import Any

from app.services.listingbuilder import build_description, build_marketplace_price, build_title
from app.services.lolz.scrapers.base_scraper import BaseScraper


FORTNITE_IMPORTANT_FIELDS = (
    "fortnite_item_id",
    "fortnite_platform",
    "fortnite_register_date",
    "fortnite_last_activity",
    "fortnite_book_level",
    "fortnite_lifetime_wins",
    "fortnite_level",
    "fortnite_season_num",
    "fortnite_books_purchased",
    "fortnite_balance",
    "fortnite_skin_count",
    "fortnite_change_email",
    "fortnite_rl_purchases",
    "fortnite_next_change_email_date",
    "fortnite_last_trans_date",
    "fortnite_xbox_linkable",
    "fortnite_psn_linkable",
    "fortnite_shop_skins_count",
    "fortnite_shop_pickaxes_count",
    "fortnite_shop_dances_count",
    "fortnite_shop_gliders_count",
    "fortnite_pickaxe_count",
    "fortnite_dance_count",
    "fortnite_glider_count",
    "fortniteSkins",
    "fortnitePickaxe",
    "fortniteDance",
    "fortniteGliders",
    "fortnitePastSeasons",
    "fortniteTransactions",
    "shopCounts",
    "accountLinks",
    "emailLoginUrl",
    "itemLink",
)


class FortniteScraper(BaseScraper):
    search_path = "/fortnite"
    builder_category = "fortnite"
    log_label = "Fortnite accounts"

    def _build_listing_row(self, item_id: str, item: dict[str, Any], markup: float) -> dict[str, Any]:
        usd_price, listing_url, detailed_item_data = self._load_item_details(item_id)
        listing_item = self._merge_listing_item(item, detailed_item_data)
        listing_item["itemLink"] = listing_url
        listing_item["source_item_id"] = item_id

        row: dict[str, Any] = {
            "source_item_id": item_id,
            "url": listing_url,
            "title": build_title(listing_item, category_name=self.builder_category),
            "description": build_description(listing_item, category_name=self.builder_category),
            "price": usd_price,
            "assigned_account": "",
            "marketplace": self.target_marketplace,
            "marketplace_price": build_marketplace_price(usd_price, markup),
            "marketplace_category": self.builder_category,
        }

        for field_name in FORTNITE_IMPORTANT_FIELDS:
            row[field_name] = listing_item.get(field_name)

        return row
