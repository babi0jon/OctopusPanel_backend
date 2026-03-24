from __future__ import annotations

from typing import Any

from app.services.g2g.session_manager.profile_info import G2GProfileInfo, get_profile_info
from app.services.g2g.session_manager.session import G2GSession
from app.services.g2g.steam_api_poster import create_steam_offer
from app.services.g2g.types import G2GListingData
from app.shared_types import G2G_MARKETPLACE
from utils.logger import get_logger


logger = get_logger(__name__)
POSTED_STATUS = "posted"
FAILED_STATUS = "failed"
KNOWN_CATEGORIES = {"steam", "cs", "fortnite"}
IMPLEMENTED_API_CATEGORIES = {"steam"}


def _build_listing_outcome(
    listing: G2GListingData,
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
        "marketplace": G2G_MARKETPLACE,
        "marketplace_category": listing.marketplace_category,
    }
    if error:
        outcome["error"] = error
    if offer_id:
        outcome["offer_id"] = offer_id
    return outcome


def _group_listings_by_assigned_account(
    listings: list[G2GListingData],
) -> list[tuple[str, list[G2GListingData]]]:
    grouped: dict[str, list[G2GListingData]] = {}
    for listing in listings:
        assigned_account = str(listing.assigned_account).strip()
        if not assigned_account:
            continue
        grouped.setdefault(assigned_account, []).append(listing)
    return list(grouped.items())


def _build_group_error_outcomes(
    listings: list[G2GListingData],
    *,
    reason: str,
    error: str,
) -> list[dict[str, Any]]:
    return [
        _build_listing_outcome(
            listing,
            status=FAILED_STATUS,
            reason=reason,
            error=error,
        )
        for listing in listings
    ]


async def _post_listings_for_profile(
    profile: G2GProfileInfo,
    listings_for_profile: list[G2GListingData],
) -> dict[str, Any]:
    posted_count = 0
    failed_missing_category = 0
    failed_unknown_category = 0
    failed_unimplemented_category = 0
    failed_count = 0
    listing_outcomes: list[dict[str, Any]] = []

    async with G2GSession(profile) as session:
        logger.info("G2G: Started account '%s' for %s listing(s)", profile.seller_id, len(listings_for_profile))

        for profile_listing_index, listing in enumerate(listings_for_profile, start=1):
            category_name = str(listing.marketplace_category).strip().lower()
            if category_name == "fn":
                category_name = "fortnite"
            if not category_name:
                failed_missing_category += 1
                failed_count += 1
                logger.warning(
                    "G2G: Marking row %s as failed because G2G_category is empty",
                    listing.row_number,
                )
                listing_outcomes.append(
                    _build_listing_outcome(
                        listing,
                        status=FAILED_STATUS,
                        reason="missing_g2g_category",
                    )
                )
                continue

            if category_name not in KNOWN_CATEGORIES:
                failed_unknown_category += 1
                failed_count += 1
                logger.warning(
                    "G2G: Marking row %s as failed because G2G_category '%s' is unsupported",
                    listing.row_number,
                    listing.marketplace_category,
                )
                listing_outcomes.append(
                    _build_listing_outcome(
                        listing,
                        status=FAILED_STATUS,
                        reason="unsupported_g2g_category",
                    )
                )
                continue

            if category_name not in IMPLEMENTED_API_CATEGORIES:
                failed_unimplemented_category += 1
                failed_count += 1
                logger.warning(
                    "G2G: Marking row %s as failed because category '%s' is not implemented yet",
                    listing.row_number,
                    category_name,
                )
                listing_outcomes.append(
                    _build_listing_outcome(
                        listing,
                        status=FAILED_STATUS,
                        reason="unimplemented_g2g_category",
                    )
                )
                continue

            try:
                logger.info(
                    "[%s | %s] Started uploading account %s | Category: %s | Price: %s",
                    profile.seller_id,
                    profile_listing_index,
                    listing.title,
                    category_name,
                    listing.marketplace_price,
                )
                offer_id = await create_steam_offer(session, profile, listing)
                posted_count += 1
                listing_outcomes.append(
                    _build_listing_outcome(
                        listing,
                        status=POSTED_STATUS,
                        reason="posted",
                        offer_id=offer_id,
                    )
                )
                logger.info(
                    "[%s | %s] Listed account with name %s. Price=%s. Offer ID=%s.",
                    profile.seller_id,
                    profile_listing_index,
                    listing.title,
                    listing.marketplace_price,
                    offer_id,
                )
            except Exception as exc:
                failed_count += 1
                logger.exception(
                    "[%s | %s] Failed to post listing '%s' (row %s). Error: %s",
                    profile.seller_id,
                    profile_listing_index,
                    listing.title,
                    listing.row_number,
                    exc,
                )
                listing_outcomes.append(
                    _build_listing_outcome(
                        listing,
                        status=FAILED_STATUS,
                        reason="posting_error",
                        error=str(exc),
                    )
                )

    logger.info(
        "G2G: Finished account '%s' with %s/%s uploaded listing(s)",
        profile.seller_id,
        posted_count,
        len(listings_for_profile),
    )
    return {
        "posted": posted_count,
        "failed_missing_category": failed_missing_category,
        "failed_unknown_category": failed_unknown_category,
        "failed_unimplemented_category": failed_unimplemented_category,
        "failed": failed_count,
        "listing_outcomes": listing_outcomes,
    }


async def post_listings(
    listings: list[G2GListingData],
    *,
    parse_run_id: int,
    source_label: str,
) -> dict[str, Any]:
    total_listings = len(listings)
    grouped_listings = _group_listings_by_assigned_account(listings)
    if not grouped_listings:
        raise ValueError(f"No assigned G2G accounts were found for parse run {parse_run_id}")

    logger.info("G2G: Loaded %s listing(s) from %s", total_listings, source_label)

    posted_count = 0
    failed_missing_profile = 0
    failed_missing_category = 0
    failed_unknown_category = 0
    failed_unimplemented_category = 0
    failed_count = 0
    profiles_used = 0
    profile_ids: list[str] = []
    listing_outcomes: list[dict[str, Any]] = []

    try:
        logger.info(
            "G2G publishing started: %s listing(s) in queue across %s assigned account(s).",
            total_listings,
            len(grouped_listings),
        )

        for assigned_account, listings_for_profile in grouped_listings:
            try:
                profile = get_profile_info(assigned_account)
            except Exception as exc:
                failed_missing_profile += len(listings_for_profile)
                failed_count += len(listings_for_profile)
                listing_outcomes.extend(
                    _build_group_error_outcomes(
                        listings_for_profile,
                        reason="missing_g2g_profile",
                        error=str(exc),
                    )
                )
                logger.warning(
                    "G2G: Assigned profile_id '%s' is unavailable for %s listing(s): %s",
                    assigned_account,
                    len(listings_for_profile),
                    exc,
                )
                continue

            try:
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
                    "G2G: Profile '%s' failed before per-listing posting started: %s",
                    profile.seller_id,
                    exc,
                )
                continue

            posted_count += int(profile_result["posted"])
            failed_missing_category += int(profile_result["failed_missing_category"])
            failed_unknown_category += int(profile_result["failed_unknown_category"])
            failed_unimplemented_category += int(profile_result["failed_unimplemented_category"])
            failed_count += int(profile_result["failed"])
            profile_outcomes = profile_result.get("listing_outcomes", [])
            if isinstance(profile_outcomes, list):
                listing_outcomes.extend(profile_outcomes)
            profiles_used += 1
            profile_ids.append(profile.seller_id)

        logger.info(
            "G2G publishing finished: %s/%s listings uploaded, %s failed without G2G_category, %s failed with unknown G2G_category, %s failed with unimplemented G2G_category, %s failed without configured account, %s failed during posting.",
            posted_count,
            total_listings,
            failed_missing_category,
            failed_unknown_category,
            failed_unimplemented_category,
            failed_missing_profile,
            failed_count,
        )

        return {
            "parse_run_id": parse_run_id,
            "marketplace": G2G_MARKETPLACE,
            "source_file": source_label,
            "total_listings": total_listings,
            "posted_listings": posted_count,
            "failed_missing_g2g_category": failed_missing_category,
            "failed_unknown_g2g_category": failed_unknown_category,
            "failed_unimplemented_g2g_category": failed_unimplemented_category,
            "failed_missing_profile": failed_missing_profile,
            "failed_listings": failed_count,
            "profiles_used": profiles_used,
            "profile_ids": profile_ids,
            "listing_outcomes": listing_outcomes,
        }
    except Exception as exc:
        logger.exception(
            "G2G posting flow failed after posting %s/%s listing(s) for parse_run_id=%s: %s",
            posted_count,
            total_listings,
            parse_run_id,
            exc,
        )
        raise
