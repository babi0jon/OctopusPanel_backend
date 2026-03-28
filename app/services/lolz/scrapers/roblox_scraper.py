from __future__ import annotations

from app.services.lolz.scrapers.base_scraper import BaseScraper


class RobloxScraper(BaseScraper):
    search_path = "/roblox"
    builder_category = "roblox"
    log_label = "Roblox accounts"
