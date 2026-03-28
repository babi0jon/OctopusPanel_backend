from __future__ import annotations

from app.services.g2g.posters.base_poster import BaseG2GPoster
from app.services.g2g.posters.cs import CsPoster
from app.services.g2g.posters.fortnite import FortnitePoster
from app.services.g2g.posters.minecraft import MinecraftPoster
from app.services.g2g.posters.roblox import RobloxPoster
from app.services.g2g.posters.steam import SteamPoster


POSTER_BY_CATEGORY: dict[str, type[BaseG2GPoster]] = {
    SteamPoster.category_name: SteamPoster,
    CsPoster.category_name: CsPoster,
    FortnitePoster.category_name: FortnitePoster,
    RobloxPoster.category_name: RobloxPoster,
    MinecraftPoster.category_name: MinecraftPoster,
}

KNOWN_CATEGORIES = frozenset(POSTER_BY_CATEGORY.keys())
IMPLEMENTED_API_CATEGORIES = frozenset(
    category for category, poster_class in POSTER_BY_CATEGORY.items() if poster_class.implemented
)


def get_poster_class(category_name: str) -> type[BaseG2GPoster]:
    try:
        return POSTER_BY_CATEGORY[category_name]
    except KeyError as exc:
        raise KeyError(f"Unsupported G2G category: {category_name}") from exc
