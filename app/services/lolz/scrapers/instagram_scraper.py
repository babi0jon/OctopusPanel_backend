from __future__ import annotations

from app.services.lolz.scrapers.base_scraper import BaseScraper
from app.shared_types import Z2U_MARKETPLACE

class InstagramScraper(BaseScraper):
    target_marketplace = Z2U_MARKETPLACE
    search_path = "/instagram"
    builder_category = "instagram"
    log_label = "Instagram accounts"
