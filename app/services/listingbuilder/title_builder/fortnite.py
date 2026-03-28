from __future__ import annotations

from typing import Any

from app.services.listingbuilder.fortnite_common import get_cosmetic_titles, get_count, get_platform_display


MAX_TITLE_LEN = 128


def build_title(item: dict[str, Any]) -> str:
    platform_display = get_platform_display(item)
    skin_titles = [title.upper() for title in get_cosmetic_titles(item, "fortniteSkins")]
    skin_count = get_count(item, "fortnite_skin_count", fallback=len(skin_titles))

    title = f"{platform_display} | ({skin_count} SKINS)"
    selected_names = ""
    for skin_title in skin_titles:
        candidate_names = f"{selected_names}, {skin_title}" if selected_names else skin_title
        candidate_title = f"{title} {candidate_names}"
        if len(candidate_title) > MAX_TITLE_LEN:
            break
        selected_names = candidate_names

    if selected_names:
        return f"{title} {selected_names}"
    return title


__all__ = ["MAX_TITLE_LEN", "build_title"]
