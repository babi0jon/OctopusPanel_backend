from __future__ import annotations

import asyncio
import random
from typing import Any

from app.services.z2u.poster.common import (
    FAILED_STATUS,
    POSTED_STATUS,
    build_listing_outcome,
)
from app.services.z2u.poster.registry import get_poster_for_category
from app.services.z2u.session_manager.profile_info import Z2UProfileInfo, get_profile_info
from app.services.z2u.session_manager.session import Z2USession, assert_profile_session_alive
from app.shared_types import MarketplaceListingData, Z2U_MARKETPLACE
from utils.logger import get_logger


logger = get_logger(__name__)
MIN_POST_DELAY_SEC = 6
MAX_POST_DELAY_SEC = 10


def _group_listings_by_assigned_account(
    listings: list[MarketplaceListingData],
) -> list[tuple[str, list[MarketplaceListingData]]]:
    grouped: dict[str, list[MarketplaceListingData]] = {}
    for listing in listings:
        assigned_account = str(listing.assigned_account).strip()
        if not assigned_account:
            continue
        grouped.setdefault(assigned_account, []).append(listing)
    return list(grouped.items())


def _build_group_error_outcomes(
    listings: list[MarketplaceListingData],
    *,
    reason: str,
    error: str,
) -> list[dict[str, Any]]:
    return [
        build_listing_outcome(
            listing,
            status=FAILED_STATUS,
            reason=reason,
            error=error,
        )
        for listing in listings
    ]


async def _post_listings_for_profile(
    profile: Z2UProfileInfo,
    listings_for_profile: list[MarketplaceListingData],
) -> dict[str, Any]:
    posted_count = 0
    failed_missing_category = 0
    failed_unknown_category = 0
    failed_count = 0
    listing_outcomes: list[dict[str, Any]] = []

    async with Z2USession(profile) as session:
        logger.info("Z2U: Started username '%s' for %s listing(s)", profile.username, len(listings_for_profile))

        for profile_listing_index, listing in enumerate(listings_for_profile, start=1):
            category_name = str(listing.marketplace_category).strip().lower()
            if not category_name:
                failed_missing_category += 1
                failed_count += 1
                logger.warning(
                    "Z2U: Marking row %s as failed because marketplace_category is empty",
                    listing.row_number,
                )
                listing_outcomes.append(
                    build_listing_outcome(
                        listing,
                        status=FAILED_STATUS,
                        reason="missing_z2u_category",
                    )
                )
                continue

            try:
                poster = get_poster_for_category(category_name)
            except KeyError:
                failed_unknown_category += 1
                failed_count += 1
                logger.warning(
                    "Z2U: Marking row %s as failed because category '%s' is unsupported",
                    listing.row_number,
                    listing.marketplace_category,
                )
                listing_outcomes.append(
                    build_listing_outcome(
                        listing,
                        status=FAILED_STATUS,
                        reason="unsupported_z2u_category",
                    )
                )
                continue

            try:
                logger.info(
                    "[%s | %s] Started uploading account %s | Category: %s | Price: %s",
                    profile.username,
                    profile_listing_index,
                    listing.title,
                    category_name,
                    listing.marketplace_price,
                )
                offer_id = await poster(session, profile, listing)
                posted_count += 1
                listing_outcomes.append(
                    build_listing_outcome(
                        listing,
                        status=POSTED_STATUS,
                        reason="posted",
                        offer_id=offer_id,
                    )
                )
                logger.info(
                    "[%s | %s] Listed account with name %s. Price=%s. Offer ID=%s.",
                    profile.username,
                    profile_listing_index,
                    listing.title,
                    listing.marketplace_price,
                    offer_id,
                )
            except Exception as exc:
                failed_count += 1
                logger.exception(
                    "[%s | %s] Failed to post listing '%s' (row %s). Error: %s",
                    profile.username,
                    profile_listing_index,
                    listing.title,
                    listing.row_number,
                    exc,
                )
                listing_outcomes.append(
                    build_listing_outcome(
                        listing,
                        status=FAILED_STATUS,
                        reason="posting_error",
                        error=str(exc),
                    )
                )

            if profile_listing_index < len(listings_for_profile):
                await asyncio.sleep(random.uniform(MIN_POST_DELAY_SEC, MAX_POST_DELAY_SEC))

    logger.info(
        "Z2U: Finished username '%s' with %s/%s uploaded listing(s)",
        profile.username,
        posted_count,
        len(listings_for_profile),
    )
    return {
        "posted": posted_count,
        "failed_missing_category": failed_missing_category,
        "failed_unknown_category": failed_unknown_category,
        "failed": failed_count,
        "listing_outcomes": listing_outcomes,
    }


async def post_listings(
    listings: list[MarketplaceListingData],
    *,
    parse_run_id: int,
    source_label: str,
) -> dict[str, Any]:
    total_listings = len(listings)
    grouped_listings = _group_listings_by_assigned_account(listings)
    if not grouped_listings:
        raise ValueError(f"No assigned Z2U accounts were found for parse run {parse_run_id}")

    logger.info("Z2U: Loaded %s listing(s) from %s", total_listings, source_label)

    posted_count = 0
    failed_missing_category = 0
    failed_unknown_category = 0
    failed_count = 0
    usernames_used: list[str] = []
    listing_outcomes: list[dict[str, Any]] = []

    try:
        logger.info(
            "Z2U publishing started: %s listing(s) in queue across %s assigned username(s).",
            total_listings,
            len(grouped_listings),
        )

        for assigned_account, listings_for_profile in grouped_listings:
            try:
                profile = get_profile_info(assigned_account)
            except Exception as exc:
                failed_count += len(listings_for_profile)
                listing_outcomes.extend(
                    _build_group_error_outcomes(
                        listings_for_profile,
                        reason="missing_z2u_profile",
                        error=str(exc),
                    )
                )
                logger.warning(
                    "Z2U: Assigned username '%s' is unavailable for %s listing(s): %s",
                    assigned_account,
                    len(listings_for_profile),
                    exc,
                )
                continue

            try:
                await assert_profile_session_alive(profile.username)
                profile_result = await _post_listings_for_profile(profile, listings_for_profile)
            except Exception as exc:
                failed_count += len(listings_for_profile)
                listing_outcomes.extend(
                    _build_group_error_outcomes(
                        listings_for_profile,
                        reason="profile_session_error",
                        error=str(exc),
                    )
                )
                logger.exception(
                    "Z2U: Username '%s' failed before per-listing posting started: %s",
                    profile.username,
                    exc,
                )
                continue

            posted_count += int(profile_result["posted"])
            failed_missing_category += int(profile_result["failed_missing_category"])
            failed_unknown_category += int(profile_result["failed_unknown_category"])
            failed_count += int(profile_result["failed"])
            profile_outcomes = profile_result.get("listing_outcomes", [])
            if isinstance(profile_outcomes, list):
                listing_outcomes.extend(profile_outcomes)
            usernames_used.append(profile.username)

        logger.info(
            "Z2U publishing finished: %s/%s listings uploaded, %s failed with missing marketplace_category, %s failed with unsupported marketplace_category, %s failed during posting.",
            posted_count,
            total_listings,
            failed_missing_category,
            failed_unknown_category,
            failed_count,
        )

        return {
            "parse_run_id": parse_run_id,
            "marketplace": Z2U_MARKETPLACE,
            "source_file": source_label,
            "total_listings": total_listings,
            "posted_listings": posted_count,
            "failed_missing_z2u_category": failed_missing_category,
            "failed_unknown_z2u_category": failed_unknown_category,
            "failed_listings": failed_count,
            "usernames_used": len(usernames_used),
            "usernames": usernames_used,
            "listing_outcomes": listing_outcomes,
        }
    except Exception as exc:
        logger.exception(
            "Z2U posting flow failed after posting %s/%s listing(s) for parse_run_id=%s: %s",
            posted_count,
            total_listings,
            parse_run_id,
            exc,
        )
        raise
