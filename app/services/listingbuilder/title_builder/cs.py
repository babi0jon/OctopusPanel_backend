from __future__ import annotations

from typing import Any

from app.services.listingbuilder.utils import build_compact_title


MAX_TITLE_LEN = 128


def build_title(item: dict[str, Any]) -> str:
    return build_compact_title(item.get("title"), MAX_TITLE_LEN)


__all__ = ["MAX_TITLE_LEN", "build_title"]
