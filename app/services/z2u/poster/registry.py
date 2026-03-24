from collections.abc import Awaitable, Callable

from app.services.z2u.poster.instagram.poster import post_instagram_listing
from app.services.z2u.poster.tiktok.poster import post_tiktok_listing
from app.services.z2u.session_manager.profile_info import Z2UProfileInfo
from app.services.z2u.session_manager.session import Z2USession
from app.shared_types import MarketplaceListingData


Z2UPoster = Callable[[Z2USession, Z2UProfileInfo, MarketplaceListingData], Awaitable[str]]

POSTER_REGISTRY: dict[str, Z2UPoster] = {
    "instagram": post_instagram_listing,
    "tiktok": post_tiktok_listing,
}


def get_poster_for_category(category_name: str) -> Z2UPoster:
    normalized = str(category_name or "").strip().lower()
    try:
        return POSTER_REGISTRY[normalized]
    except KeyError as exc:
        raise KeyError(f"Unsupported Z2U category: {category_name}") from exc
