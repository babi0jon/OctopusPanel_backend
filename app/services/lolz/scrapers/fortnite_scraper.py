from app.services.lolz.scrapers.base_scraper import BaseScraper


class FortniteScraper(BaseScraper):
    search_path = "/fortnite"
    builder_category = "fortnite"
    log_label = "Fortnite accounts"
