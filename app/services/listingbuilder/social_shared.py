from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from app.services.listingbuilder.utils import _to_int


YEAR_PATTERN = re.compile(r"\b20\d{2}\b")
TRAILING_ID_PATTERN = re.compile(r"^\d+$")


@dataclass(frozen=True)
class GeomatchIndex:
    english_by_alias: dict[str, str]
    max_alias_tokens: int


def _geomatch_path() -> Path:
    return Path(__file__).resolve().parents[3] / "data" / "geomatch.csv"


def _normalize_country_text(value: Any) -> str:
    text = str(value or "").strip().lower().replace("_", " ")
    text = re.sub(r"[\W_]+", " ", text, flags=re.UNICODE)
    return " ".join(text.split())


@lru_cache(maxsize=1)
def load_geomatch_index() -> GeomatchIndex:
    path = _geomatch_path()
    if not path.exists():
        raise FileNotFoundError(f"Geo match database not found: {path}")

    english_by_alias: dict[str, str] = {}
    max_alias_tokens = 1

    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle, delimiter=";")
        for row in reader:
            if len(row) < 5:
                continue

            english_name = str(row[3] or "").strip()
            russian_name = str(row[4] or "").strip()
            if not english_name:
                continue

            for alias_value in (english_name, russian_name):
                normalized_alias = _normalize_country_text(alias_value)
                if not normalized_alias:
                    continue
                alias_tokens = normalized_alias.split()
                if not alias_tokens:
                    continue
                english_by_alias[normalized_alias] = english_name
                if len(alias_tokens) > max_alias_tokens:
                    max_alias_tokens = len(alias_tokens)

    return GeomatchIndex(english_by_alias=english_by_alias, max_alias_tokens=max_alias_tokens)


def resolve_english_country_name(value: Any) -> str | None:
    normalized_value = _normalize_country_text(value)
    if not normalized_value:
        return None
    return load_geomatch_index().english_by_alias.get(normalized_value)


def extract_country_from_text(text: Any) -> str | None:
    normalized_text = _normalize_country_text(text)
    if not normalized_text:
        return None

    index = load_geomatch_index()

    resolved_exact = index.english_by_alias.get(normalized_text)
    if resolved_exact:
        return resolved_exact

    title_tokens = normalized_text.split()
    if not title_tokens:
        return None

    max_window = min(index.max_alias_tokens, len(title_tokens))
    for window_size in range(max_window, 0, -1):
        for start in range(0, len(title_tokens) - window_size + 1):
            candidate_alias = " ".join(title_tokens[start : start + window_size])
            english_name = index.english_by_alias.get(candidate_alias)
            if english_name:
                return english_name

    return None


def extract_country_from_item(item: dict[str, Any], *field_names: str) -> str | None:
    for field_name in field_names:
        resolved = resolve_english_country_name(item.get(field_name))
        if resolved:
            return resolved
    return None


def extract_registration_year_from_title(title: Any) -> str | None:
    match = YEAR_PATTERN.search(str(title or ""))
    return match.group(0) if match else None


def extract_int_value(item: dict[str, Any], field_names: list[str], *, default: int = 0) -> int:
    for field_name in field_names:
        parsed = _to_int(item.get(field_name))
        if parsed is not None:
            return parsed
    return default


def extract_offer_id(item: dict[str, Any], field_names: list[str]) -> str:
    for field_name in field_names:
        value = str(item.get(field_name) or "").strip()
        if value:
            return value
    return ""


def extract_lolz_item_id_from_url(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""

    path = urlparse(text).path.strip("/")
    if not path:
        return ""

    candidate = path.split("/", 1)[0].strip()
    if TRAILING_ID_PATTERN.match(candidate):
        return candidate
    return ""
