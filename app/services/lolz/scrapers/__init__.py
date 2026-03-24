from app.services.lolz.scrapers.base_scraper import BaseScraper, LolzSchemaError
from app.services.lolz.scrapers.cs_scraper import CsScraper
from app.services.lolz.scrapers.fortnite_scraper import FortniteScraper
from app.services.lolz.scrapers.instagram_scraper import InstagramScraper
from app.services.lolz.scrapers.scraper_registry import (
    create_scraper_for_url,
    detect_platform,
)
from app.services.lolz.scrapers.steam_scraper import SteamScraper
from app.services.lolz.scrapers.tiktok_scraper import TiktokScraper

__all__ = [
    "BaseScraper",
    "LolzSchemaError",
    "SteamScraper",
    "CsScraper",
    "FortniteScraper",
    "InstagramScraper",
    "TiktokScraper",
    "detect_platform",
    "create_scraper_for_url",
]
