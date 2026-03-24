from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import parse_qs, urlencode, urlparse


G2G_API_BASE_URL = "https://sls.g2g.com"
DEFAULT_G2G_PAGE_SIZE = 20
DEFAULT_G2G_ACCOUNTS_CAT_ID = "5830014a-b974-45c6-9672-b51e83112fb7"


def extract_first_query_value(url: str, key: str) -> str:
    values = parse_qs(urlparse(url).query).get(key, [])
    if not values:
        return ""
    return str(values[0]).strip()


def build_g2g_api_url(path: str, params: Mapping[str, object]) -> str:
    query_text = urlencode(params, doseq=False)
    return f"{G2G_API_BASE_URL}{path}?{query_text}"


def build_live_offer_cache_key(cat_id: str, page_number: int) -> str:
    return f"cat_id={cat_id}&status=live&page={page_number}"
