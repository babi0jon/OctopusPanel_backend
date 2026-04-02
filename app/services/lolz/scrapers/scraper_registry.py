from __future__ import annotations

import logging
from dataclasses import dataclass
from urllib.parse import urlparse

from app.services.lolz.client import LolzClient
from app.services.lolz.scrapers.base_scraper import BaseScraper
from app.services.lolz.scrapers.cs_scraper import CsScraper
from app.services.lolz.scrapers.fortnite_scraper import FortniteScraper
from app.services.lolz.scrapers.minecraft_scraper import MinecraftScraper
from app.services.lolz.scrapers.roblox_scraper import RobloxScraper
from app.services.lolz.scrapers.steam_scraper import SteamScraper


@dataclass(frozen=True)
class ScraperRegistration:
    key: str
    scraper_class: type[BaseScraper]
    supported_paths: tuple[str, ...]


SCRAPER_REGISTRATIONS = (
    ScraperRegistration(
        key="cs",
        scraper_class=CsScraper,
        supported_paths=("/steam/cs2-prime",),
    ),
    ScraperRegistration(
        key="steam",
        scraper_class=SteamScraper,
        supported_paths=("/steam",),
    ),
    ScraperRegistration(
        key="fortnite",
        scraper_class=FortniteScraper,
        supported_paths=("/fortnite",),
    ),
    ScraperRegistration(
        key="roblox",
        scraper_class=RobloxScraper,
        supported_paths=("/roblox",),
    ),
    ScraperRegistration(
        key="minecraft",
        scraper_class=MinecraftScraper,
        supported_paths=("/minecraft",),
    ),
)

SCRAPER_BY_KEY: dict[str, type[BaseScraper]] = {
    registration.key: registration.scraper_class
    for registration in SCRAPER_REGISTRATIONS
}

SUPPORTED_LOLZ_LINK_LABELS = tuple(
    path
    for registration in SCRAPER_REGISTRATIONS
    for path in registration.supported_paths
)


def _match_registration(normalized_path: str) -> ScraperRegistration | None:
    for registration in SCRAPER_REGISTRATIONS:
        for supported_path in registration.supported_paths:
            if normalized_path.startswith(supported_path):
                return registration
    return None


def detect_platform(url: str) -> str:
    normalized_url = str(url or "").strip()
    normalized_path = urlparse(normalized_url).path.lower().rstrip("/")

    if not normalized_path:
        raise ValueError("LOLZ category link is required")

    registration = _match_registration(normalized_path)
    if registration is not None:
        return registration.key

    supported_links = ", ".join(SUPPORTED_LOLZ_LINK_LABELS)
    raise ValueError(
        f"Unsupported LOLZ category link path: {normalized_url!r}. Supported paths: {supported_links}"
    )


def create_scraper_for_url(
    url: str,
    client: LolzClient,
    logger: logging.Logger,
) -> BaseScraper:
    scraper_key = detect_platform(url)
    scraper_class = SCRAPER_BY_KEY[scraper_key]
    return scraper_class(client=client, logger=logger)
