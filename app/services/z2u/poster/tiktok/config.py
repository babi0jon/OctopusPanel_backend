from typing import Any


TIKTOK_HEADER_OVERRIDES = {
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
    "sec-ch-ua": '"Not:A-Brand";v="99", "Google Chrome";v="145", "Chromium";v="145"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
}
TIKTOK_LISTING_TEMPLATE: dict[str, Any] = {
    "service_id": 5,
    "game_id": 12381,
    "category_id": 5,
    "item_id": 0,
    "transaction_mode": 5,
    "term_of_validity": "7",
    "insurance": "7",
    "pro_disabled": "0",
    "option_set": 1,
    "online_date": "8",
    "currency_type": "USD",
    "buy_multiple": "0",
    "attr_id": "33",
    "platform_id": ["150"],
    "device_id": ["158", "159", "497"],
    "area_id": ["35"],
    "country_id": [str(index) for index in range(1, 240)],
    "title": "Tiktok 100 subs",
    "description": "New and fresh with bot followers",
    "unit_price": "4",
    "less_num": "1",
    "stock_num": "1",
    "max_num": "",
    "protag_id": [],
    "info_num": {},
    "imgurls": [],
    "other_category_id": "",
    "discountList": [],
    "info": {
        "207": "100",
        "208": "",
        "209": "",
        "210": "",
        "211": "",
        "213": "All Country",
        "343": "no",
        "344": "Can be changed immediately",
        "496": "2026-03-10",
        "639": " not activated",
        "640": " not activated",
        "661": "",
    },
}


def build_tiktok_bootstrap_calls() -> tuple[tuple[str, str, list[tuple[str, str]]], ...]:
    listing = TIKTOK_LISTING_TEMPLATE
    return (
        (
            "loadDetails",
            "/sell/loadDetails",
            [("service", str(listing["service_id"])), ("game_id", str(listing["game_id"]))],
        ),
        (
            "loadCustomhtml",
            "/Platform/Sell/loadCustomhtml.html",
            [
                ("gid", str(listing["game_id"])),
                ("cid", str(listing["category_id"])),
                ("count", "0"),
                ("sidnum", "0"),
            ],
        ),
        (
            "showTransMode",
            "/Sell/publicEntrance.html",
            [
                ("id", str(listing["attr_id"])),
                ("type", "showTransMode"),
                ("game_id", str(listing["game_id"])),
                ("category_id", str(listing["category_id"])),
            ],
        ),
        (
            "getDeviceByPlatform",
            "/sell/getDeviceByPlatform",
            [("platform_id", str(listing["platform_id"][0]))],
        ),
        (
            "getCountryByArea",
            "/sell/getCountryByArea",
            [("area", str(listing["area_id"][0]))],
        ),
        (
            "showTransField",
            "/Sell/publicEntrance.html",
            [
                ("id", str(listing["category_id"])),
                ("type", "showTransField"),
                ("game_id", str(listing["game_id"])),
                ("category_id", str(listing["category_id"])),
            ],
        ),
    )
