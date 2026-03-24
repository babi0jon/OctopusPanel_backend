from __future__ import annotations

import re

OFFER_ID_RE = re.compile(r"offer\s*#\s*(\d+)", re.IGNORECASE)


def extract_offer_id_from_description(description: str | None) -> int | None:
    if not description:
        return None

    match = OFFER_ID_RE.search(description)
    if not match:
        return None

    try:
        return int(match.group(1))
    except (TypeError, ValueError):
        return None
