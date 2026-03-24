from __future__ import annotations

import re
from datetime import datetime


GAMES_OWNED_LABELS = ["200+", "150+", "100+", "70+", "50+", "30+", "10+", "5+", "4 or below"]
_GAMES_COUNT_RE = re.compile(r"(?im)^\s*Games\s*Count\s*:\s*([0-9][0-9,\s]*)\b")
_REGISTRATION_YEAR_RE = re.compile(r"(?im)^\s*.*Registration\s*Date\s*:\s*.*?(\d{4})\s*$")
_REGISTRATION_COUNTRY_RE = re.compile(
    r"(?im)^\s*.*Registration\s*Country\s*:\s*([^\(\r\n]+?)\s*(?:\(|$)"
)


def extract_games_count(description: str) -> int:
    text = str(description).strip()
    if not text:
        raise ValueError("Description is empty; cannot extract Games Count")

    match = _GAMES_COUNT_RE.search(text)
    if match is None:
        raise ValueError("Could not find 'Games Count: N' in description")

    number_text = re.sub(r"[,\s]", "", match.group(1))
    if not number_text.isdigit():
        raise ValueError("Games Count value is not a valid integer")

    return int(number_text)


def map_games_count_to_dropdown_value(games_count: int) -> str:
    if games_count >= 200:
        return "200+"
    if games_count >= 150:
        return "150+"
    if games_count >= 100:
        return "100+"
    if games_count >= 70:
        return "70+"
    if games_count >= 50:
        return "50+"
    if games_count >= 30:
        return "30+"
    if games_count >= 10:
        return "10+"
    if games_count >= 5:
        return "5+"
    return "4 or below"


def extract_steam_age(description: str) -> int:
    match = _REGISTRATION_YEAR_RE.search(str(description))
    if match is None:
        raise ValueError("Could not find Steam registration year in description")
    return max(0, datetime.now().year - int(match.group(1)))


def extract_registration_country(description: str) -> str:
    match = _REGISTRATION_COUNTRY_RE.search(str(description))
    if match is None:
        raise ValueError("Could not find Registration Country in description")
    return match.group(1).strip()
