from __future__ import annotations

from urllib.parse import urlparse

from app.services.lolz.client import LolzMarketClientProtocol, LoggerProtocol
from app.services.lolz.scrapers.base_scraper import BaseScraper
from app.services.lolz.scrapers.cs_scraper import CsScraper
from app.services.lolz.scrapers.fortnite_scraper import FortniteScraper
from app.services.lolz.scrapers.instagram_scraper import InstagramScraper
from app.services.lolz.scrapers.steam_scraper import SteamScraper
from app.services.lolz.scrapers.tiktok_scraper import TiktokScraper


SCRAPER_BY_KEY: dict[str, type[BaseScraper]] = {
    "steam": SteamScraper,
    "cs": CsScraper,
    "fortnite": FortniteScraper,
    "instagram": InstagramScraper,
    "tiktok": TiktokScraper,
}

SUPPORTED_LOLZ_LINK_LABELS = ("/steam", "/steam/cs2-prime", "/fortnite", "/instagram", "/tiktok")


def detect_platform(url: str) -> str:
    normalized_url = str(url or "").strip()
    normalized_path = urlparse(normalized_url).path.lower().rstrip("/")

    if not normalized_path:
        raise ValueError("LOLZ category link is required")

    if normalized_path.startswith("/fortnite"):
        return "fortnite"
    if normalized_path.startswith("/instagram"):
        return "instagram"
    if normalized_path.startswith("/tiktok"):
        return "tiktok"
    if "/steam/cs2-prime" in normalized_path:
        return "cs"
    if normalized_path.startswith("/steam"):
        return "steam"

    supported_links = ", ".join(SUPPORTED_LOLZ_LINK_LABELS)
    raise ValueError(
        f"Unsupported LOLZ category link path: {normalized_url!r}. Supported paths: {supported_links}"
    )


def create_scraper_for_url(
    url: str,
    client: LolzMarketClientProtocol,
    logger: LoggerProtocol,
) -> BaseScraper:
    scraper_key = detect_platform(url)
    scraper_class = SCRAPER_BY_KEY[scraper_key]
    return scraper_class(client=client, logger=logger)
