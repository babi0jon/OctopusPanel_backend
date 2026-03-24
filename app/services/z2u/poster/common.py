import json
from decimal import Decimal, InvalidOperation
from typing import Any

from rnet import Emulation  # type: ignore[import-not-found]

from app.services.z2u.session_manager.session import Z2USession, Z2U_BASE_URL
from app.shared_types import MarketplaceListingData, Z2U_MARKETPLACE


POSTED_STATUS = "posted"
FAILED_STATUS = "failed"
Z2U_EMULATION = getattr(Emulation, "Chrome145", Emulation.Chrome142)
BASE_POST_HEADERS = {
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Referer": f"{Z2U_BASE_URL}/sell/create",
    "X-Requested-With": "XMLHttpRequest",
}
MIN_Z2U_UNIT_PRICE = Decimal("1.10")


def merge_headers(*header_sets: dict[str, str] | None) -> dict[str, str]:
    merged: dict[str, str] = {}
    for header_set in header_sets:
        if header_set:
            merged.update(header_set)
    return merged


def build_ajax_headers(overrides: dict[str, str] | None = None) -> dict[str, str]:
    return merge_headers(
        BASE_POST_HEADERS,
        {"Accept": "application/json, text/javascript, */*; q=0.01"},
        overrides,
    )


def build_form_headers(overrides: dict[str, str] | None = None) -> dict[str, str]:
    return merge_headers(
        BASE_POST_HEADERS,
        {
            "Accept": "*/*",
            "Origin": Z2U_BASE_URL,
        },
        overrides,
    )


def build_json_headers(overrides: dict[str, str] | None = None) -> dict[str, str]:
    return merge_headers(
        build_form_headers(),
        {"Content-Type": "application/json"},
        overrides,
    )


def get_header(headers: Any, name: str) -> str | None:
    for key in (name, name.lower(), name.upper(), name.title()):
        try:
            value = headers.get(key)
        except Exception:
            value = None
        if value is None:
            continue
        if isinstance(value, bytes):
            return value.decode("utf-8", "ignore")
        return str(value)
    return None


def response_status(resp: Any) -> int:
    try:
        return resp.status.as_int()
    except Exception:
        try:
            return int(resp.status)
        except Exception:
            return -1


async def read_text(resp: Any) -> str:
    try:
        text = await resp.text()
        return text if isinstance(text, str) else str(text)
    except Exception as exc:
        return f"<failed to read text: {type(exc).__name__}: {exc}>"


def try_json_from_text(text: str) -> Any:
    stripped = text.lstrip("\ufeff \t\r\n")
    if not stripped:
        return None
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        return None


def preview(text: str, limit: int = 800) -> str:
    return text[:limit]


def normalize_unit_price(raw_price: str, fallback_price: str) -> str:
    normalized_price = str(raw_price or "").strip()
    if not normalized_price:
        return str(fallback_price or "").strip()

    try:
        parsed_price = Decimal(normalized_price)
    except InvalidOperation:
        return normalized_price

    if parsed_price < MIN_Z2U_UNIT_PRICE:
        return "1.10"
    return normalized_price


async def fetch_submit_token(
    session: Z2USession,
    *,
    headers: dict[str, str],
    emulation: Any = Z2U_EMULATION,
) -> str:
    resp = await session.get("/public/createToken", headers=headers, emulation=emulation)
    token = get_header(resp.headers, "__token__")
    if token:
        return token

    raise RuntimeError(
        "Z2U token request did not return __token__. "
        f"status={response_status(resp)} content_type={get_header(resp.headers, 'content-type')!r} "
        f"body_preview={preview(await read_text(resp))!r}"
    )


async def submit_sell_info(
    session: Z2USession,
    payload: dict[str, Any],
    *,
    headers: dict[str, str],
    emulation: Any = Z2U_EMULATION,
) -> dict[str, Any]:
    resp = await session.post("/sell/submitSellInfo", headers=headers, json=payload, emulation=emulation)
    body_text = await read_text(resp)
    body = try_json_from_text(body_text)

    if not isinstance(body, dict):
        raise RuntimeError(
            "Z2U submit returned a non-JSON response. "
            f"status={response_status(resp)} content_type={get_header(resp.headers, 'content-type')!r} "
            f"body_preview={preview(body_text, 1500)!r}"
        )

    data = body.get("data")
    if isinstance(data, dict) and data.get("custom"):
        raise RuntimeError(f"Z2U validation error: {data['custom']}")

    code = body.get("code")
    if code in (0, 1) or str(code) in {"0", "1"}:
        return body

    raise RuntimeError(f"Unexpected Z2U submit response: {body!r}")


def extract_offer_id(body: dict[str, Any]) -> str:
    for container in (body, body.get("data")):
        if not isinstance(container, dict):
            continue
        for key in ("offer_id", "goods_id", "product_id", "id"):
            value = str(container.get(key) or "").strip()
            if value:
                return value
    return "submitted"


def build_listing_outcome(
    listing: MarketplaceListingData,
    *,
    status: str,
    reason: str,
    error: str | None = None,
    offer_id: str | None = None,
) -> dict[str, Any]:
    outcome: dict[str, Any] = {
        "listing_id": listing.listing_id,
        "source_item_id": listing.source_item_id,
        "row_number": listing.row_number,
        "status": status,
        "reason": reason,
        "title": listing.title,
        "marketplace": Z2U_MARKETPLACE,
        "marketplace_category": listing.marketplace_category,
    }
    if error:
        outcome["error"] = error
    if offer_id:
        outcome["offer_id"] = offer_id
    return outcome
