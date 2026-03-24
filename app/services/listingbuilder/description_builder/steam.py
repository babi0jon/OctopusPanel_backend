from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any

from app.services.listingbuilder.spintax import render_spintax
from app.services.listingbuilder.steam_shared import extract_game_entries, resolve_steam_games_count
from app.services.listingbuilder.template_loader import load_description_template
from app.services.listingbuilder.utils import (
    _description_currency_suffix,
    _format_amount,
    _to_float,
    _to_int,
)


def _append_template_section(lines: list[str], template_text: str) -> None:
    section_lines = [line for line in str(template_text or "").splitlines()]
    if not section_lines:
        return

    lines.append("")
    lines.extend(section_lines)


def _format_money(value: float | None, suffix: str) -> str | None:
    if value is None:
        return None
    return f"{_format_amount(value)}{suffix}"


def _format_created_date(value: Any) -> str | None:
    timestamp = _to_int(value)
    if timestamp is None or timestamp <= 0:
        return None
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%d %b %Y")


def _yes_no(value: Any) -> str | None:
    if isinstance(value, bool):
        return "Yes" if value else "No"

    numeric_value = _to_int(value)
    if numeric_value is not None:
        return "Yes" if numeric_value > 0 else "No"

    raw_value = str(value or "").strip().lower()
    if raw_value in {"yes", "true", "1"}:
        return "Yes"
    if raw_value in {"no", "false", "0"}:
        return "No"
    return None


def _non_empty_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _format_list_or_text(value: Any) -> str | None:
    if isinstance(value, (list, tuple, set)):
        values = [str(entry).strip() for entry in value if str(entry).strip()]
        return ", ".join(values) if values else None

    text = _non_empty_text(value)
    if not text:
        return None
    if text.lower() in {"[]", "none", "no", "no bans", "n/a", "na", "-", "0"}:
        return None
    return text


def _format_trade_limit(value: Any) -> str | None:
    if isinstance(value, bool):
        return "Yes" if value else "No"

    numeric_value = _to_float(value)
    if numeric_value is not None:
        if numeric_value <= 0:
            return "No"
        return _format_amount(numeric_value)

    text = _non_empty_text(value)
    if not text:
        return None
    if text.lower() in {"no", "none", "n/a", "na", "unknown", "false", "0", "-"}:
        return "No"
    return text


def _format_balance(item: dict[str, Any], money_suffix: str) -> str | None:
    raw_balance = item.get("steam_balance")
    if raw_balance is not None:
        text_balance = str(raw_balance).strip()
        if text_balance:
            match = re.search(r"-?\d+(?:[.,]\d+)?", text_balance)
            numeric_balance = None
            suffix = ""
            if match is not None:
                numeric_text = match.group(0).replace(",", ".")
                numeric_balance = _to_float(numeric_text)
                suffix = (text_balance[: match.start()] + text_balance[match.end() :]).strip()

            if numeric_balance is not None:
                if suffix:
                    return f"{_format_amount(numeric_balance)} {suffix}".strip()
                return _format_money(numeric_balance, money_suffix)
            return text_balance

    converted_balance = _to_float(item.get("steam_converted_balance"))
    return _format_money(converted_balance, money_suffix)


def _collect_ban_lines(item: dict[str, Any]) -> list[str]:
    lines: list[str] = []

    vac_ban = _yes_no(item.get("vac"))
    vac_games = _format_list_or_text(item.get("vac_list"))
    community_ban = _yes_no(item.get("rt"))
    mm_ban = _yes_no(item.get("mm_ban"))
    trade_ban = _yes_no(item.get("trade_ban"))
    trade_limit = _format_trade_limit(item.get("trade_limit"))

    if vac_ban == "Yes":
        lines.append("✦ VAC Ban: Yes")
    if vac_games:
        lines.append(f"✦ VAC Games: {vac_games}")
    if community_ban == "Yes":
        lines.append("✦ Community Ban: Yes")
    if mm_ban == "Yes":
        lines.append("✦ MM Ban: Yes")
    if trade_ban == "Yes":
        lines.append("✦ Trade Ban: Yes")
    if trade_limit and trade_limit != "No":
        lines.append(f"✦ Trade Limit: {trade_limit}")

    return lines


def build_description(item: dict[str, Any]) -> str:
    top_text, bottom_text = load_description_template("steam")

    lines: list[str] = []
    money_suffix = _description_currency_suffix(item.get("price_currency"))

    games_count = resolve_steam_games_count(item)

    total_games_amount = _to_float(item.get("steam_total_games_rub"))
    total_purchased_amount = _to_float(item.get("steam_total_purchased_rub"))

    offer_id = _to_int(item.get("item_id"))
    if offer_id is not None:
        lines.append(f"Offer #{offer_id} is available.")

    games_for_amount = _format_money(total_games_amount, money_suffix)
    if games_count is not None and games_for_amount is not None:
        lines.append(f"{games_count} Games For {games_for_amount}")

    _append_template_section(lines, render_spintax(top_text))

    account_lines: list[str] = []

    total_games_label = _format_money(total_games_amount, money_suffix)
    if total_games_label is not None:
        account_lines.append(f"✦ Total games for the amount: {total_games_label}")

    total_purchased_label = _format_money(total_purchased_amount, money_suffix)
    if total_purchased_label is not None:
        account_lines.append(f"✦ Total purchases on account: {total_purchased_label}")

    steam_inventory = _format_money(_to_float(item.get("steam_inv_value")), money_suffix)
    if steam_inventory is not None:
        account_lines.append(f"✦ Steam Inventory: {steam_inventory}")

    balance_label = _format_balance(item, money_suffix)
    if balance_label is not None:
        account_lines.append(f"✦ Balance: {balance_label}")

    points = _to_int(item.get("steam_points"))
    if points is not None:
        account_lines.append(f"✦ Points: {points}")

    created_date = _format_created_date(item.get("steam_register_date"))
    if created_date:
        account_lines.append(f"✦ Registration Date: {created_date}")

    level = _to_int(item.get("steam_level"))
    if level is not None:
        account_lines.append(f"✦ Account level: {level}")

    has_activated_keys = _yes_no(item.get("steam_has_activated_keys"))
    if has_activated_keys:
        account_lines.append(f"✦ Has activated keys: {has_activated_keys}")

    country = str(item.get("steam_country") or "").strip()
    if country:
        account_lines.append(
            f"✦ Registration Country: {country} (You can play from any country)"
        )

    ban_lines = _collect_ban_lines(item)

    game_lines: list[str] = []
    for entry in extract_game_entries(item):
        game_line = f"✦ {entry.title}"
        if entry.playtime_hours_float is not None:
            game_line += f" - {entry.playtime_hours_float:.2f}h"
        game_lines.append(game_line)

    if ban_lines or account_lines or game_lines:
        lines.append("")
        lines.append("Account details:")

    if ban_lines:
        lines.append("")
        lines.append("Bans:")
        lines.extend(ban_lines)

    if game_lines:
        lines.append("")
        if games_count is not None:
            lines.append(f"Games Count: {games_count}")
        else:
            lines.append(f"Games Count: {len(game_lines)}")
        lines.extend(game_lines)

    if account_lines:
        lines.append("")
        lines.extend(account_lines)

    _append_template_section(lines, render_spintax(bottom_text))
    return "\n".join(lines).strip()


__all__ = ["build_description"]
