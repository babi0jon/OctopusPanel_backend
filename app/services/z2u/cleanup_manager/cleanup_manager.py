from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.queries.listings import delete_listings_by_source_item_ids
from app.services.lolz.item_state_checker import LolzItemStateChecker
from app.services.z2u.cleanup_manager.z2u_live_listing_client import (
    INSTAGRAM_MANAGE_LIST_TARGET,
    Z2ULiveListing,
    Z2ULiveListingClient,
)
from app.services.z2u.session_manager.profile_info import Z2UProfileInfo, get_profile_info, load_profile_infos
from app.services.z2u.session_manager.session import assert_profile_session_alive
from utils.logger import get_logger


logger = get_logger(__name__)


@dataclass
class CleanupStats:
    profiles_processed: int = 0
    profiles_failed: int = 0
    total_offers_seen: int = 0
    offers_with_parsed_item_id: int = 0
    offers_marked_for_removal: int = 0
    offers_deleted: int = 0
    offers_delete_failed: int = 0
    offers_kept: int = 0
    offers_skipped_parse_error: int = 0
    offers_skipped_lolz_error: int = 0
    db_rows_deleted: int = 0
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "profiles_processed": self.profiles_processed,
            "profiles_failed": self.profiles_failed,
            "total_offers_seen": self.total_offers_seen,
            "offers_with_parsed_item_id": self.offers_with_parsed_item_id,
            "offers_marked_for_removal": self.offers_marked_for_removal,
            "offers_deleted": self.offers_deleted,
            "offers_delete_failed": self.offers_delete_failed,
            "offers_kept": self.offers_kept,
            "offers_skipped_parse_error": self.offers_skipped_parse_error,
            "offers_skipped_lolz_error": self.offers_skipped_lolz_error,
            "offers_scanned": self.total_offers_seen,
            "offers_removed": self.offers_deleted,
            "db_rows_deleted": self.db_rows_deleted,
            "errors": self.errors,
        }


async def _classify_listing(
    listing: Z2ULiveListing,
    lolz_checker: LolzItemStateChecker,
) -> tuple[str, Z2ULiveListing, str | None, str | None]:
    item_id = str(listing.lolz_item_id or "").strip()
    if not item_id:
        return ("skip_parse", listing, None, None)

    try:
        item_state_result = await lolz_checker.check_item_state(item_id)
    except Exception:
        return ("skip_lolz", listing, item_id, None)

    item_state = item_state_result.item_state
    if item_state_result.should_remove:
        return ("remove", listing, item_id, item_state)
    if item_state_result.should_keep:
        return ("keep", listing, item_id, item_state)
    return ("skip_lolz", listing, item_id, item_state)


def _resolve_cleanup_profiles(username: str | None) -> list[Z2UProfileInfo]:
    if username:
        return [get_profile_info(username)]

    configured_profiles = load_profile_infos()
    if not configured_profiles:
        raise ValueError("No Z2U usernames are configured in data/profile-info.txt")
    return configured_profiles


def _validate_cleanup_stats(stats: CleanupStats, *, username: str, delete_all: bool) -> None:
    parsed_total = stats.offers_with_parsed_item_id + stats.offers_skipped_parse_error
    if parsed_total != stats.total_offers_seen:
        raise ValueError(
            "Z2U cleanup accounting mismatch for "
            f"username={username}: parsed_or_skipped={parsed_total} total={stats.total_offers_seen}"
        )

    if delete_all:
        if stats.offers_marked_for_removal != stats.total_offers_seen:
            raise ValueError(
                "Z2U cleanup accounting mismatch for "
                f"username={username}: remove={stats.offers_marked_for_removal} total={stats.total_offers_seen}"
            )
        if stats.offers_kept != 0 or stats.offers_skipped_lolz_error != 0:
            raise ValueError(
                "Z2U cleanup accounting mismatch for "
                f"username={username}: kept={stats.offers_kept} lolz_skip={stats.offers_skipped_lolz_error}"
            )
        return

    classified_total = (
        stats.offers_kept
        + stats.offers_marked_for_removal
        + stats.offers_skipped_parse_error
        + stats.offers_skipped_lolz_error
    )
    if classified_total != stats.total_offers_seen:
        raise ValueError(
            "Z2U cleanup accounting mismatch for "
            f"username={username}: classified={classified_total} total={stats.total_offers_seen}"
        )


async def _cleanup_single_profile(
    profile: Z2UProfileInfo,
    lolz_token: str,
    *,
    delete_all: bool = False,
) -> dict[str, Any]:
    stats = CleanupStats()
    await assert_profile_session_alive(profile.username)
    logger.info("Z2U cleanup started: username=%s delete_all=%s", profile.username, delete_all)

    async with Z2ULiveListingClient(profile) as client:
        listings = await client.get_all_live_listings(INSTAGRAM_MANAGE_LIST_TARGET)
        stats.total_offers_seen = len(listings)

        removable_listings: list[Z2ULiveListing] = []
        if delete_all:
            for listing in listings:
                item_id = str(listing.lolz_item_id or "").strip()
                if item_id:
                    stats.offers_with_parsed_item_id += 1
                else:
                    stats.offers_skipped_parse_error += 1
                stats.offers_marked_for_removal += 1
                removable_listings.append(listing)
        else:
            async with LolzItemStateChecker(lolz_token) as lolz_checker:
                for listing in listings:
                    action, listing_obj, item_id, _item_state = await _classify_listing(listing, lolz_checker)
                    if item_id is not None:
                        stats.offers_with_parsed_item_id += 1

                    if action == "skip_parse":
                        stats.offers_skipped_parse_error += 1
                    elif action == "skip_lolz":
                        stats.offers_skipped_lolz_error += 1
                    elif action == "keep":
                        stats.offers_kept += 1
                    elif action == "remove":
                        stats.offers_marked_for_removal += 1
                        removable_listings.append(listing_obj)

        _validate_cleanup_stats(stats, username=profile.username, delete_all=delete_all)

        if stats.offers_skipped_parse_error > 0:
            logger.warning(
                "Z2U cleanup: skipped %s listing(s) without LOLZ id for username=%s",
                stats.offers_skipped_parse_error,
                profile.username,
            )
        if stats.offers_skipped_lolz_error > 0:
            logger.warning(
                "Z2U cleanup: skipped %s listing(s) after LOLZ check failed for username=%s",
                stats.offers_skipped_lolz_error,
                profile.username,
            )

        if removable_listings:
            deleted_count, failed_count, deleted_listing_ids = await client.delete_listings(
                INSTAGRAM_MANAGE_LIST_TARGET,
                [listing.listing_id for listing in removable_listings],
            )
            stats.offers_deleted += deleted_count
            stats.offers_delete_failed += failed_count
            deleted_listing_ids_set = set(deleted_listing_ids)
            deleted_source_item_ids = {
                str(listing.lolz_item_id).strip()
                for listing in removable_listings
                if listing.listing_id in deleted_listing_ids_set and str(listing.lolz_item_id).strip()
            }
            if deleted_source_item_ids:
                stats.db_rows_deleted += await delete_listings_by_source_item_ids(deleted_source_item_ids)
        else:
            logger.info("Z2U cleanup: nothing to delete for username=%s", profile.username)

    logger.info(
        (
            "Z2U cleanup finished: username=%s checked=%s kept=%s remove=%s "
            "deleted=%s db_deleted=%s delete_failed=%s parse_skip=%s lolz_skip=%s"
        ),
        profile.username,
        stats.total_offers_seen,
        stats.offers_kept,
        stats.offers_marked_for_removal,
        stats.offers_deleted,
        stats.db_rows_deleted,
        stats.offers_delete_failed,
        stats.offers_skipped_parse_error,
        stats.offers_skipped_lolz_error,
    )
    return stats.as_dict()


async def run_cleanup_manager_async(
    *,
    username: str | None = None,
    lolz_token: str,
    delete_all: bool = False,
) -> dict[str, Any]:
    profiles = _resolve_cleanup_profiles(username)
    aggregate = CleanupStats()

    for profile in profiles:
        try:
            result = await _cleanup_single_profile(profile, lolz_token, delete_all=delete_all)
        except Exception as exc:
            aggregate.profiles_failed += 1
            aggregate.errors.append(f"{profile.username}: {exc}")
            logger.exception(
                "Z2U cleanup failed for username=%s delete_all=%s error=%s",
                profile.username,
                delete_all,
                exc,
            )
            continue

        aggregate.profiles_processed += 1
        aggregate.total_offers_seen += int(result.get("total_offers_seen", 0))
        aggregate.offers_with_parsed_item_id += int(result.get("offers_with_parsed_item_id", 0))
        aggregate.offers_marked_for_removal += int(result.get("offers_marked_for_removal", 0))
        aggregate.offers_deleted += int(result.get("offers_deleted", 0))
        aggregate.offers_delete_failed += int(result.get("offers_delete_failed", 0))
        aggregate.offers_kept += int(result.get("offers_kept", 0))
        aggregate.offers_skipped_parse_error += int(result.get("offers_skipped_parse_error", 0))
        aggregate.offers_skipped_lolz_error += int(result.get("offers_skipped_lolz_error", 0))
        aggregate.db_rows_deleted += int(result.get("db_rows_deleted", 0))

    if not profiles:
        raise ValueError("No Z2U usernames are configured in data/profile-info.txt")

    return aggregate.as_dict()


def run_cleanup_manager(
    *,
    username: str | None = None,
    lolz_token: str,
    delete_all: bool = False,
) -> dict[str, Any]:
    import asyncio

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(
            run_cleanup_manager_async(username=username, lolz_token=lolz_token, delete_all=delete_all)
        )

    raise RuntimeError(
        "run_cleanup_manager() cannot be used inside an active event loop. "
        "Use run_cleanup_manager_async() instead."
    )


__all__ = ["run_cleanup_manager", "run_cleanup_manager_async"]
