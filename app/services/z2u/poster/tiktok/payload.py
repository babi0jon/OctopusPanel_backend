from copy import deepcopy
from typing import Any

from app.services.z2u.poster.common import normalize_unit_price
from app.services.z2u.poster.tiktok.config import TIKTOK_LISTING_TEMPLATE
from app.shared_types import MarketplaceListingData


def build_tiktok_payload(listing: MarketplaceListingData, token: str) -> dict[str, Any]:
    config = deepcopy(TIKTOK_LISTING_TEMPLATE)
    info = {str(key): str(value) for key, value in config["info"].items()}
    max_num = str(config["max_num"]) if config.get("max_num") else ""
    title = str(listing.title).strip() or str(config["title"])
    description = str(listing.description).strip() or str(config["description"])
    unit_price = normalize_unit_price(str(listing.marketplace_price), str(config["unit_price"]))

    return {
        "game_id": int(config["game_id"]),
        "category_id": int(config["category_id"]),
        "item_id": int(config["item_id"]),
        "term_of_validity": str(config["term_of_validity"]),
        "insurance": str(config["insurance"]),
        "pro_disabled": str(config["pro_disabled"]),
        "transaction_mode": [str(config["transaction_mode"])],
        "attr_id": str(config["attr_id"]),
        "platform_id": [str(value) for value in config["platform_id"]],
        "device_id": [str(value) for value in config["device_id"]],
        "area_id": [str(value) for value in config["area_id"]],
        "country_id": [str(value) for value in config["country_id"]],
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
