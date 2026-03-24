from app.services.z2u.poster.common import (
    Z2U_EMULATION,
    build_ajax_headers,
    build_form_headers,
    build_json_headers,
    extract_offer_id,
    fetch_submit_token,
    response_status,
    submit_sell_info,
)
from app.services.z2u.poster.tiktok.config import (
    TIKTOK_HEADER_OVERRIDES,
    TIKTOK_LISTING_TEMPLATE,
    build_tiktok_bootstrap_calls,
)
from app.services.z2u.poster.tiktok.payload import build_tiktok_payload
from app.services.z2u.session_manager.profile_info import Z2UProfileInfo
from app.services.z2u.session_manager.session import Z2USession
from app.shared_types import MarketplaceListingData
from utils.logger import get_logger


logger = get_logger(__name__)


async def _bootstrap_tiktok_flow(session: Z2USession) -> None:
    ajax_headers = build_ajax_headers(TIKTOK_HEADER_OVERRIDES)
    form_headers = build_form_headers(TIKTOK_HEADER_OVERRIDES)
    listing = TIKTOK_LISTING_TEMPLATE

    search_game_path = f"/sell/searchGame.html?keyword=Tiktok&service_id={listing['service_id']}"
    resp = await session.get(search_game_path, headers=ajax_headers, emulation=Z2U_EMULATION)
    if response_status(resp) >= 400:
        raise RuntimeError(f"TikTok bootstrap step searchGame failed with status {response_status(resp)}")

    search_product_path = f"/sell/searchProduct?keyword=Tiktok&service_id={listing['service_id']}"
    resp = await session.get(search_product_path, headers=ajax_headers, emulation=Z2U_EMULATION)
    if response_status(resp) >= 400:
        raise RuntimeError(f"TikTok bootstrap step searchProduct failed with status {response_status(resp)}")

    for label, path, form_data in build_tiktok_bootstrap_calls():
        resp = await session.post(path, headers=form_headers, form=form_data, emulation=Z2U_EMULATION)
        if response_status(resp) >= 400:
            raise RuntimeError(f"TikTok bootstrap step {label} failed with status {response_status(resp)}")


async def post_tiktok_listing(
    session: Z2USession,
    profile: Z2UProfileInfo,
    listing: MarketplaceListingData,
) -> str:
    _ = profile
    ajax_headers = build_ajax_headers(TIKTOK_HEADER_OVERRIDES)
    json_headers = build_json_headers(TIKTOK_HEADER_OVERRIDES)

    logger.info("Z2U TikTok: bootstrapping row=%s title=%s", listing.row_number, listing.title)
    await _bootstrap_tiktok_flow(session)

    logger.info("Z2U TikTok: fetching token for row=%s title=%s", listing.row_number, listing.title)
    token = await fetch_submit_token(session, headers=ajax_headers, emulation=Z2U_EMULATION)
    payload = build_tiktok_payload(listing, token)

    logger.info("Z2U TikTok: submitting row=%s title=%s", listing.row_number, listing.title)
    body = await submit_sell_info(session, payload, headers=json_headers, emulation=Z2U_EMULATION)
    offer_id = extract_offer_id(body)
    logger.info("Z2U TikTok: submitted row=%s offer_id=%s", listing.row_number, offer_id)
    return offer_id
