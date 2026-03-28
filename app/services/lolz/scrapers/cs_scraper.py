from app.services.lolz.scrapers.base_scraper import BaseScraper


class CsScraper(BaseScraper):
    search_path = "/steam/cs2-prime"
    builder_category = "cs"
    log_label = "CS accounts"
