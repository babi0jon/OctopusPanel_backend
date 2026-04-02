from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select

from app.database import async_session_maker
from app.config import get_settings
from app.models import Listing
from app.queries.listings import delete_listings_by_source_item_ids
from app.services.dropbox_imguploader.delete import delete_fortnite_images
from app.services.g2g.session_manager.profile_info import G2GProfileInfo, get_profile_info, load_profile_infos
from app.services.lolz.item_state_checker import LolzItemStateChecker
from utils.logger import get_logger

from app.services.g2g.cleanup_manager.g2g_live_offer_client import G2GLiveOfferClient, G2GLiveOffer
from app.services.g2g.cleanup_manager.offer_description_parser import extract_offer_id_from_description


logger = get_logger(__name__)
FORTNITE_CATEGORY = "fortnite"


def _log_offer_decision(offer: G2GLiveOffer, item_id: int | None, action_label: str) -> None:
    item_id_text = "" if item_id is None else str(item_id)
    logger.info(f"{action_label}: {offer.title} | LOLZ {item_id_text} | G2G {offer.offer_id}")


async def _cleanup_deleted_fortnite_dropbox_images(source_item_ids: set[str]) -> int:
    if not source_item_ids:
        return 0

    async with async_session_maker() as session:
        rows = (
            await session.execute(
                select(Listing.source_item_id).where(
                    Listing.source_item_id.in_(source_item_ids),
                    Listing.marketplace_category == FORTNITE_CATEGORY,
                )
            )
        ).scalars().all()

    fortnite_item_ids = {
        str(source_item_id).strip()
        for source_item_id in rows
        if str(source_item_id).strip()
    }
    if not fortnite_item_ids:
        return 0

    settings = get_settings()
    for item_id in fortnite_item_ids:
        await asyncio.to_thread(delete_fortnite_images, item_id, settings=settings)

    logger.info("Deleted Dropbox images for %s Fortnite item(s).", len(fortnite_item_ids))
    return len(fortnite_item_ids)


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
            "offers_skipped_no_item_id": self.offers_skipped_parse_error,
            "offers_skipped_g2g_error": self.offers_delete_failed,
            "errors": self.errors,
        }


async def _classify_offer(
    offer: G2GLiveOffer,
    lolz_checker: LolzItemStateChecker,
) -> tuple[str, G2GLiveOffer, int | None, str | None]:
    """
    Returns:
        ("remove" | "keep" | "skip_parse" | "skip_lolz", offer, item_id, item_state)
    """
    item_id = extract_offer_id_from_description(offer.description)
    if item_id is None:
        return ("skip_parse", offer, None, None)

    try:
        item_state_result = await lolz_checker.check_item_state(item_id)
    except Exception:
        return ("skip_lolz", offer, item_id, None)

    item_state = item_state_result.item_state
    if item_state_result.should_remove:
        return ("remove", offer, item_id, item_state)

    if item_state_result.should_keep:
        return ("keep", offer, item_id, item_state)

    return ("skip_lolz", offer, item_id, item_state)


async def _cleanup_single_profile(
    profile: G2GProfileInfo,
    lolz_token: str,
    delete_all: bool = False,
) -> dict[str, Any]:
    stats = CleanupStats()
    account_key = profile.seller_id
    if delete_all:
        logger.info(f"Starting cleanup for G2G account {account_key}. Delete all is enabled.")
    else:
        logger.info(f"Starting cleanup for G2G account {account_key}.")

    try:
        async with G2GLiveOfferClient(profile=profile) as g2g_client:
            offers_context = await g2g_client.open_accounts_offers_page()
            total_pages = 0

            async def process_page(
                page_number: int,
                page_offers: list[G2GLiveOffer],
                lolz_checker: LolzItemStateChecker | None,
            ) -> int:
                page_kept = 0
                page_removed = 0
                page_skip_parse = 0
                page_skip_lolz = 0
                page_deleted = 0
                page_db_deleted = 0
                stats.total_offers_seen += len(page_offers)
                logger.info(f"Checking page {page_number} of {total_pages}.")

                removable_by_cache_key: dict[str, list[str]] = {}
                removable_source_item_ids_by_offer_id: dict[str, str] = {}

                for offer in page_offers:
                    if delete_all:
                        parsed_item_id = extract_offer_id_from_description(offer.description)
                        if parsed_item_id is not None:
                            stats.offers_with_parsed_item_id += 1
                            removable_source_item_ids_by_offer_id[offer.offer_id] = str(parsed_item_id)
                        stats.offers_marked_for_removal += 1
                        page_removed += 1
                        removable_by_cache_key.setdefault(offer.cache_key, []).append(offer.offer_id)
                        _log_offer_decision(offer, parsed_item_id, "Remove")
                    else:
                        if lolz_checker is None:
                            raise RuntimeError("LOLZ checker is not initialized")

                        action, offer_obj, item_id, item_state = await _classify_offer(offer, lolz_checker)

                        if item_id is not None:
                            stats.offers_with_parsed_item_id += 1

                        if action == "skip_parse":
                            stats.offers_skipped_parse_error += 1
                            page_skip_parse += 1
                            logger.info(f"Skip: could not find LOLZ id | G2G {offer_obj.offer_id}")
                        elif action == "skip_lolz":
                            stats.offers_skipped_lolz_error += 1
                            page_skip_lolz += 1
                            logger.info(f"Skip: LOLZ request failed | LOLZ {item_id or ''} | G2G {offer_obj.offer_id}")
                        elif action == "keep":
                            stats.offers_kept += 1
                            page_kept += 1
                            _log_offer_decision(offer_obj, item_id, "Keep")
                        elif action == "remove":
                            stats.offers_marked_for_removal += 1
                            page_removed += 1
                            removable_by_cache_key.setdefault(offer_obj.cache_key, []).append(offer_obj.offer_id)
                            if item_id is not None:
                                removable_source_item_ids_by_offer_id[offer_obj.offer_id] = str(item_id)
                            _log_offer_decision(offer_obj, item_id, "Remove")

                logger.info(
                    f"Page {page_number} checked. Keep: {page_kept}. Remove: {page_removed}. "
                    f"Skipped: {page_skip_parse + page_skip_lolz}."
                )

                if removable_by_cache_key:
                    logger.info(
                        f"Deleting {sum(len(offer_ids) for offer_ids in removable_by_cache_key.values())} offers from page {page_number}."
                    )
                    deleted_count, failed_count, deleted_offer_ids = await g2g_client.remove_offer_groups(
                        offers_context=offers_context,
                        grouped_offer_ids=removable_by_cache_key,
                        batch_size=1,
                    )
                    stats.offers_deleted += deleted_count
                    stats.offers_delete_failed += failed_count
                    page_deleted = deleted_count
                    deleted_source_item_ids = {
                        removable_source_item_ids_by_offer_id[offer_id]
                        for offer_id in deleted_offer_ids
                        if offer_id in removable_source_item_ids_by_offer_id
                    }
                    await _cleanup_deleted_fortnite_dropbox_images(deleted_source_item_ids)
                    page_db_deleted = await delete_listings_by_source_item_ids(deleted_source_item_ids)
                    stats.db_rows_deleted += page_db_deleted
                else:
                    logger.info(f"No offers need to be deleted on page {page_number}.")

                if page_db_deleted:
                    logger.info(f"Deleted {page_db_deleted} listing row(s) from database on page {page_number}.")
                logger.info(f"Finished page {page_number} of {total_pages}.")
                return page_deleted

            if delete_all:
                while True:
                    pass_deleted = 0
                    restart_from_first_page = False

                    first_page_offers = await g2g_client.get_live_offers_page(offers_context, 1)
                    pagination = await g2g_client.get_live_offer_pagination(offers_context)
                    total_pages = pagination.total_pages if pagination.total_pages > 0 else (1 if first_page_offers else 0)
                    logger.info(f"Found {pagination.total_result} live offers on {total_pages} pages.")

                    if total_pages < 1:
                        logger.info("No live offers left to check.")
                        break

                    pass_deleted += await process_page(1, first_page_offers, None)

                    for page_number in range(2, total_pages + 1):
                        page_offers = await g2g_client.get_live_offers_page(offers_context, page_number)
                        if not page_offers:
                            logger.info(f"Page {page_number} no longer exists after deletions. Returning to page 1.")
                            restart_from_first_page = True
                            break
                        pass_deleted += await process_page(page_number, page_offers, None)

                    if restart_from_first_page and pass_deleted > 0:
                        logger.info("Starting again from page 1 to catch shifted offers.")
                        continue

                    if pass_deleted == 0:
                        logger.info("No more offers need to be deleted.")
                    break
            else:
                lolz_checker = LolzItemStateChecker(lolz_token)
                while True:
                    pass_deleted = 0
                    restart_from_first_page = False

                    first_page_offers = await g2g_client.get_live_offers_page(offers_context, 1)
                    pagination = await g2g_client.get_live_offer_pagination(offers_context)
                    total_pages = pagination.total_pages if pagination.total_pages > 0 else (1 if first_page_offers else 0)
                    logger.info(f"Found {pagination.total_result} live offers on {total_pages} pages.")

                    if total_pages < 1:
                        logger.info("No live offers left to check.")
                        break

                    pass_deleted += await process_page(1, first_page_offers, lolz_checker)

                    for page_number in range(2, total_pages + 1):
                        page_offers = await g2g_client.get_live_offers_page(offers_context, page_number)
                        if not page_offers:
                            logger.info(f"Page {page_number} no longer exists after deletions. Returning to page 1.")
                            restart_from_first_page = True
                            break
                        pass_deleted += await process_page(page_number, page_offers, lolz_checker)

                    if restart_from_first_page and pass_deleted > 0:
                        logger.info("Starting again from page 1 to catch shifted offers.")
                        continue

                    if pass_deleted == 0:
                        logger.info("No more offers need to be deleted.")
                    break

            stats.profiles_processed += 1
            logger.info(
                f"Cleanup finished for account {account_key}. Checked: {stats.total_offers_seen}. "
                f"Kept: {stats.offers_kept}. Deleted: {stats.offers_deleted}. "
                f"DB rows deleted: {stats.db_rows_deleted}. Failed deletions: {stats.offers_delete_failed}."
            )
            return stats.as_dict()
    except Exception as exc:
        stats.profiles_failed += 1
        stats.errors.append(f"{account_key}: {exc}")
        logger.warning(f"Cleanup failed for account {account_key}: {exc}")
        return stats.as_dict()


async def run_cleanup_manager_async(
    profile_id: str | None,
    lolz_token: str,
    delete_all: bool,
    profile_ids: list[str] | None = None,
) -> dict[str, Any]:
    if profile_ids is not None:
        target_profiles = [
            get_profile_info(str(candidate).strip())
            for candidate in profile_ids
            if str(candidate).strip()
        ]
    elif profile_id:
        target_profiles = [get_profile_info(str(profile_id).strip())]
    else:
        target_profiles = load_profile_infos()

    if not target_profiles:
        raise ValueError(
            "No G2G profiles were provided for cleanup. "
            "Pass profile_id explicitly or populate data/profile-info.txt."
        )

    logger.info(f"Cleanup will run for {len(target_profiles)} account(s).")
    aggregate_stats = CleanupStats()

    for profile_index, target_profile in enumerate(target_profiles, start=1):
        logger.info(f"Starting account {profile_index} of {len(target_profiles)}: {target_profile.seller_id}.")
        try:
            profile_result = await _cleanup_single_profile(
                profile=target_profile,
                lolz_token=lolz_token,
                delete_all=delete_all,
            )
        except Exception as exc:
            profile_result = CleanupStats(
                profiles_failed=1,
                errors=[f"{target_profile.seller_id}: {exc}"],
            ).as_dict()

        aggregate_stats.profiles_processed += int(profile_result.get("profiles_processed", 0))
        aggregate_stats.profiles_failed += int(profile_result.get("profiles_failed", 0))
        aggregate_stats.total_offers_seen += int(profile_result.get("total_offers_seen", 0))
        aggregate_stats.offers_with_parsed_item_id += int(
            profile_result.get("offers_with_parsed_item_id", 0)
        )
        aggregate_stats.offers_marked_for_removal += int(
            profile_result.get("offers_marked_for_removal", 0)
        )
        aggregate_stats.offers_deleted += int(profile_result.get("offers_deleted", 0))
        aggregate_stats.offers_delete_failed += int(profile_result.get("offers_delete_failed", 0))
        aggregate_stats.offers_kept += int(profile_result.get("offers_kept", 0))
        aggregate_stats.offers_skipped_parse_error += int(
            profile_result.get("offers_skipped_parse_error", 0)
        )
        aggregate_stats.offers_skipped_lolz_error += int(
            profile_result.get("offers_skipped_lolz_error", 0)
        )
        aggregate_stats.db_rows_deleted += int(profile_result.get("db_rows_deleted", 0))
        aggregate_stats.errors.extend(profile_result.get("errors", []))

        logger.info(
            f"Finished account {profile_index} of {len(target_profiles)}. "
            f"Checked: {aggregate_stats.total_offers_seen}. Deleted: {aggregate_stats.offers_deleted}. "
            f"DB rows deleted: {aggregate_stats.db_rows_deleted}."
        )

    logger.info(
        f"Cleanup finished. Accounts processed: {aggregate_stats.profiles_processed}. "
        f"Accounts failed: {aggregate_stats.profiles_failed}. Checked: {aggregate_stats.total_offers_seen}. "
        f"Kept: {aggregate_stats.offers_kept}. Deleted: {aggregate_stats.offers_deleted}. "
        f"DB rows deleted: {aggregate_stats.db_rows_deleted}. "
        f"Failed deletions: {aggregate_stats.offers_delete_failed}."
    )
    return aggregate_stats.as_dict()


def run_cleanup_manager(
    profile_id: str | None = None,
    lolz_token: str | None = None,
    delete_all: bool = False,
) -> dict[str, Any]:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise RuntimeError(
            "run_cleanup_manager() cannot be used inside an active event loop. "
            "Use run_cleanup_manager_async() instead."
        )

    resolved_lolz_token = str(lolz_token or get_settings().lolz_api_token or "").strip()
    return asyncio.run(
        run_cleanup_manager_async(
            profile_id=profile_id,
            lolz_token=resolved_lolz_token,
            delete_all=delete_all,
        )
    )
