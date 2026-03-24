from copy import deepcopy
from datetime import date
import re
from typing import Any

from app.services.z2u.poster.instagram.config import INSTAGRAM_LISTING_TEMPLATE
from app.services.z2u.poster.common import normalize_unit_price
from app.shared_types import MarketplaceListingData


INSTAGRAM_AGE_BUCKETS = (
    "Less than a month",
    "1 to 3 months",
    "3 to 6 months",
    "6 to 12 months",
    "1 to 3 years",
    "3 to 6 years",
    "More than 6 years",
)
INSTAGRAM_AGE_UNSELECTED = "Please Select"
_DESCRIPTION_AGE_RE = re.compile(r"(?im)^\s*.*Account age\s*:\s*([^\r\n]+?)\s*$")
_YEAR_RE = re.compile(r"^20\d{2}$")


def _resolve_account_age_for_info(description: str) -> str:
    match = _DESCRIPTION_AGE_RE.search(str(description or ""))
    if match is None:
        return INSTAGRAM_AGE_UNSELECTED

    raw_value = match.group(1).strip()
    if raw_value in INSTAGRAM_AGE_BUCKETS:
        return raw_value
    if not _YEAR_RE.fullmatch(raw_value):
        return INSTAGRAM_AGE_UNSELECTED

    account_start = date(int(raw_value), 1, 1)
    today = date.today()
    month_delta = (today.year - account_start.year) * 12 + (today.month - account_start.month)
    if today.day < account_start.day:
        month_delta -= 1

    if month_delta < 1:
        return "Less than a month"
    if month_delta < 3:
        return "1 to 3 months"
    if month_delta < 6:
        return "3 to 6 months"
    if month_delta < 12:
        return "6 to 12 months"
    if month_delta < 36:
        return "1 to 3 years"
    if month_delta < 72:
        return "3 to 6 years"
    return "More than 6 years"


def build_instagram_payload(listing: MarketplaceListingData, token: str) -> dict[str, Any]:
    config = deepcopy(INSTAGRAM_LISTING_TEMPLATE)
    info = {str(key): str(value) for key, value in config["info"].items()}
    max_num = str(config["max_num"]) if config.get("max_num") else ""
    title = str(listing.title).strip() or str(config["title"])
    description = str(listing.description).strip() or str(config["description"])
    unit_price = normalize_unit_price(str(listing.marketplace_price), str(config["unit_price"]))
    info["37"] = _resolve_account_age_for_info(description)

    return {
        "game_id": int(config["game_id"]),
        "category_id": int(config["category_id"]),
        "item_id": int(config["item_id"]),
        "term_of_validity": str(config["term_of_validity"]),
        "insurance": str(config["insurance"]),
        "pro_disabled": str(config["pro_disabled"]),
        "transaction_mode": [str(config["transaction_mode"])],
        "customList": [
            {
                "title": title,
                "discription": description,
                "currency_type": str(config["currency_type"]),
                "unit_price": unit_price,
                "less_num": str(config["less_num"]),
                "stock_num": str(config["stock_num"]),
                "buy_multiple": str(config["buy_multiple"]),
                "max_num": max_num,
                "protag_id": list(config["protag_id"]),
                "info": info,
                "info_num": dict(config["info_num"]),
                "imgurls": list(config["imgurls"]),
                "other_category_id": str(config["other_category_id"]),
            }
        ],
        "discountList": list(config["discountList"]),
        "__token__": str(token),
        "option_set": int(config["option_set"]),
        "description": "",
        "stock_num": "",
        "currency_type": str(config["currency_type"]),
        "buy_multiple": str(config["buy_multiple"]),
        "max_num": "",
        "less_num": "",
        "unit_price": "",
        "online_date": str(config["online_date"]),
    }
