from __future__ import annotations

from typing import Any

from app.services.listingbuilder.description_builder import build_description_for_category
from app.services.listingbuilder.price import build_g2g_price, build_marketplace_price
from app.services.listingbuilder.title_builder import build_title_for_category


DEFAULT_CATEGORY_NAME = "steam"


def build_title(item: dict[str, Any], category_name: str = DEFAULT_CATEGORY_NAME) -> str:
    return build_title_for_category(category_name, item)


def build_description(item: dict[str, Any], category_name: str = DEFAULT_CATEGORY_NAME) -> str:
    return build_description_for_category(category_name, item)


__all__ = [
    "build_title",
    "build_description",
    "build_g2g_price",
    "build_marketplace_price",
    "DEFAULT_CATEGORY_NAME",
]
