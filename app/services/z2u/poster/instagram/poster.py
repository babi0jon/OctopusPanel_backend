from app.services.z2u.poster.common import (
    Z2U_EMULATION,
    build_form_headers,
    build_json_headers,
    extract_offer_id,
    fetch_submit_token,
    submit_sell_info,
)
from app.services.z2u.poster.instagram.config import INSTAGRAM_HEADER_OVERRIDES
from app.services.z2u.poster.instagram.payload import build_instagram_payload
from app.services.z2u.session_manager.profile_info import Z2UProfileInfo
from app.services.z2u.session_manager.session import Z2USession
from app.shared_types import MarketplaceListingData
from utils.logger import get_logger


logger = get_logger(__name__)


async def post_instagram_listing(
    session: Z2USession,
    profile: Z2UProfileInfo,
    listing: MarketplaceListingData,
) -> str:
    _ = profile
    token_headers = build_form_headers(INSTAGRAM_HEADER_OVERRIDES)
    submit_headers = build_json_headers(INSTAGRAM_HEADER_OVERRIDES)

    logger.info("Z2U Instagram: fetching token for row=%s title=%s", listing.row_number, listing.title)
    token = await fetch_submit_token(session, headers=token_headers, emulation=Z2U_EMULATION)
    payload = build_instagram_payload(listing, token)

    logger.info("Z2U Instagram: submitting row=%s title=%s", listing.row_number, listing.title)
    body = await submit_sell_info(session, payload, headers=submit_headers, emulation=Z2U_EMULATION)
    offer_id = extract_offer_id(body)
    logger.info("Z2U Instagram: submitted row=%s offer_id=%s", listing.row_number, offer_id)
    return offer_id
