from app.services.lolz.scrapers.base_scraper import BaseScraper


class SteamScraper(BaseScraper):
    search_path = "/steam"
    builder_category = "steam"
    log_label = "Steam accounts"
