from __future__ import annotations

from typing import Any


def _to_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _format_amount(value: float) -> str:
    if value.is_integer():
        return str(int(value))
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _title_currency_suffix(value: Any) -> str:
    code = str(value or "").strip().lower()
    mapping = {"usd": "$", "eur": "EUR", "gbp": "GBP", "rub": "RUB"}
    return mapping.get(code, "")


def _description_currency_suffix(value: Any) -> str:
    code = str(value or "").strip().lower()
    mapping = {"usd": "$", "eur": " EUR", "gbp": " GBP", "rub": " RUB"}
    return mapping.get(code, "")


def normalize_whitespace(value: Any) -> str:
    return " ".join(str(value or "").split())


def build_compact_title(raw_title: Any, max_length: int) -> str:
    normalized_title = normalize_whitespace(raw_title)
    if len(normalized_title) <= max_length:
        return normalized_title

    words = normalized_title.split()
    compact_title = ""
    for word in words:
        candidate = f"{compact_title} {word}".strip()
        if len(candidate) > max_length:
            break
        compact_title = candidate

    return compact_title or normalized_title[:max_length]
