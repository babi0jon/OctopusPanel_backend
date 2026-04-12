from __future__ import annotations

from app.services.g2g.posters.base_poster import BaseG2GPoster
from app.services.g2g.posters.common import FAILED_STATUS, POSTED_STATUS, build_listing_outcome
from app.services.g2g.posters.poster_registry import (
    KNOWN_CATEGORIES,
    POSTER_BY_CATEGORY,
    get_poster_class,
)

__all__ = [
    "BaseG2GPoster",
    "FAILED_STATUS",
    "KNOWN_CATEGORIES",
    "POSTED_STATUS",
    "POSTER_BY_CATEGORY",
    "build_listing_outcome",
    "get_poster_class",
]
