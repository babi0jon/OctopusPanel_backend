from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ListingStatus
from app.queries.listings import POSTABLE_LISTING_STATUSES, list_parse_run_listings
from app.services.g2g.posters.poster_registry import IMPLEMENTED_API_CATEGORIES, KNOWN_CATEGORIES
from app.services.g2g.session_manager.profile_info import load_profile_infos as load_g2g_profile_infos
from app.services.z2u.poster.registry import POSTER_REGISTRY
from app.services.z2u.session_manager.monitor import build_z2u_monitor_status_rows
from app.services.z2u.session_manager.profile_info import load_profile_infos as load_z2u_profile_infos
from app.shared_types import G2G_MARKETPLACE, Z2U_MARKETPLACE


@dataclass(frozen=True)
class PostingValidationIssue:
    code: str
    message: str


@dataclass(frozen=True)
class PostingValidationItem:
    listing_id: int
    source_item_id: str
    title: str
    status: ListingStatus
    assigned_account: str
    marketplace_price: str
    marketplace_category: str
    eligible_for_posting: bool
    ready_to_post: bool
    issues: tuple[PostingValidationIssue, ...]


@dataclass(frozen=True)
class PostingValidationResult:
    parse_run_id: int
    marketplace: str
    ready_to_post: bool
    message: str
    total_listings: int
    eligible_listings: int
    ready_listings: int
    invalid_listings: int
    skipped_listings: int
    items: tuple[PostingValidationItem, ...]


@dataclass(frozen=True)
class ListingConfigurationCandidate:
    listing_id: int
    marketplace: str
    assigned_account: str
    marketplace_price: str
    marketplace_category: str


@dataclass(frozen=True)
class _MarketplaceValidationContext:
    marketplace: str
    configured_accounts: frozenset[str]
    accounts_with_cookie_file: frozenset[str]
    session_alive_by_account: dict[str, bool | None]
    supported_categories: frozenset[str]
    implemented_categories: frozenset[str]


async def build_posting_validation(
    db: AsyncSession,
    *,
    parse_run_id: int,
    marketplace: str,
) -> PostingValidationResult:
    marketplace_name = marketplace
    listings = await list_parse_run_listings(
        db,
        parse_run_id=parse_run_id,
        marketplace=marketplace_name,
    )
    if not listings:
        raise ValueError(f"No {marketplace_name} listings were found for parse run {parse_run_id}")

    context = await _load_marketplace_validation_context(marketplace_name)
    items: list[PostingValidationItem] = []
    eligible_listings = 0
    ready_listings = 0

    for listing in listings:
        assigned_account = str(listing.assigned_account).strip()
        eligible_for_posting = (
            listing.status in POSTABLE_LISTING_STATUSES
            and bool(assigned_account)
        )
        issues: tuple[PostingValidationIssue, ...] = ()
        if eligible_for_posting:
            eligible_listings += 1
            issues = _validate_listing_values(
                marketplace=marketplace_name,
                assigned_account=assigned_account,
                marketplace_category=str(listing.marketplace_category),
                marketplace_price=str(listing.marketplace_price).strip(),
                context=context,
                require_complete_fields=True,
                require_runtime_checks=True,
            )
            if not issues:
                ready_listings += 1

        items.append(
            PostingValidationItem(
                listing_id=int(listing.id),
                source_item_id=str(listing.source_item_id).strip(),
                title=str(listing.title).strip(),
                status=listing.status,
                assigned_account=assigned_account,
                marketplace_price=str(listing.marketplace_price).strip(),
                marketplace_category=str(listing.marketplace_category),
                eligible_for_posting=eligible_for_posting,
                ready_to_post=eligible_for_posting and not issues,
                issues=issues,
            )
        )

    invalid_listings = eligible_listings - ready_listings
    skipped_listings = len(listings) - eligible_listings
    ready_to_post = eligible_listings > 0 and invalid_listings == 0

    if eligible_listings <= 0:
        message = f"No {marketplace_name} listings are eligible for posting in parse run {parse_run_id}."
    elif ready_to_post:
        message = f"{ready_listings} {marketplace_name} listing(s) are ready to post."
    else:
        message = f"Batch has {invalid_listings} blocking listing(s) for {marketplace_name}."

    return PostingValidationResult(
        parse_run_id=parse_run_id,
        marketplace=marketplace_name,
        ready_to_post=ready_to_post,
        message=message,
        total_listings=len(listings),
        eligible_listings=eligible_listings,
        ready_listings=ready_listings,
        invalid_listings=invalid_listings,
        skipped_listings=skipped_listings,
        items=tuple(items),
    )


async def validate_listing_configurations(
    candidates: list[ListingConfigurationCandidate],
) -> dict[int, tuple[PostingValidationIssue, ...]]:
    marketplaces = {candidate.marketplace for candidate in candidates}
    contexts = {
        marketplace: await _load_marketplace_validation_context(marketplace)
        for marketplace in sorted(marketplaces)
    }

    results: dict[int, tuple[PostingValidationIssue, ...]] = {}
    for candidate in candidates:
        marketplace_name = candidate.marketplace
        results[candidate.listing_id] = _validate_listing_values(
            marketplace=marketplace_name,
            assigned_account=str(candidate.assigned_account).strip(),
            marketplace_category=str(candidate.marketplace_category),
            marketplace_price=str(candidate.marketplace_price).strip(),
            context=contexts[marketplace_name],
            require_complete_fields=False,
            require_runtime_checks=False,
        )
    return results


async def _load_marketplace_validation_context(marketplace: str) -> _MarketplaceValidationContext:
    marketplace_name = marketplace
    if marketplace_name == G2G_MARKETPLACE:
        profiles = await asyncio.to_thread(load_g2g_profile_infos)
        configured_accounts = frozenset(profile.seller_id for profile in profiles)
        accounts_with_cookie_file = frozenset(
            profile.seller_id
            for profile in profiles
            if profile.cookie_path.exists()
        )
        return _MarketplaceValidationContext(
            marketplace=marketplace_name,
            configured_accounts=configured_accounts,
            accounts_with_cookie_file=accounts_with_cookie_file,
            session_alive_by_account={},
            supported_categories=frozenset(KNOWN_CATEGORIES),
            implemented_categories=frozenset(IMPLEMENTED_API_CATEGORIES),
        )

    if marketplace_name == Z2U_MARKETPLACE:
        profiles = await asyncio.to_thread(load_z2u_profile_infos)
        monitor_rows = build_z2u_monitor_status_rows(profiles)
        configured_accounts = frozenset(profile.username for profile in profiles)
        accounts_with_cookie_file = frozenset(
            str(row["username"])
            for row in monitor_rows
            if bool(row["has_cookie_file"])
        )
        session_alive_by_account = {
            str(row["username"]): row["session_alive"]
            for row in monitor_rows
        }
        return _MarketplaceValidationContext(
            marketplace=marketplace_name,
            configured_accounts=configured_accounts,
            accounts_with_cookie_file=accounts_with_cookie_file,
            session_alive_by_account=session_alive_by_account,
            supported_categories=frozenset(POSTER_REGISTRY.keys()),
            implemented_categories=frozenset(POSTER_REGISTRY.keys()),
        )

    raise ValueError(f"Unsupported marketplace '{marketplace}'")


def _validate_listing_values(
    *,
    marketplace: str,
    assigned_account: str,
    marketplace_category: str,
    marketplace_price: str,
    context: _MarketplaceValidationContext,
    require_complete_fields: bool,
    require_runtime_checks: bool,
) -> tuple[PostingValidationIssue, ...]:
    issues: list[PostingValidationIssue] = []
    account_name = str(assigned_account).strip()
    category_name = marketplace_category
    price_value = str(marketplace_price).strip()

    if not account_name:
        if require_complete_fields:
            issues.append(
                PostingValidationIssue(
                    code="missing_assigned_account",
                    message="Assigned account is required before posting.",
                )
            )
    elif account_name not in context.configured_accounts:
        issues.append(
            PostingValidationIssue(
                code="unknown_assigned_account",
                message=f"Assigned account '{account_name}' is not configured for {marketplace}.",
            )
        )
    else:
        if require_runtime_checks and account_name not in context.accounts_with_cookie_file:
            issues.append(
                PostingValidationIssue(
                    code="missing_cookie_file",
                    message=f"Configured account '{account_name}' is missing a cookie file.",
                )
            )
        session_alive = context.session_alive_by_account.get(account_name)
        if require_runtime_checks and session_alive is False:
            issues.append(
                PostingValidationIssue(
                    code="session_unavailable",
                    message=f"Configured account '{account_name}' has an invalid or expired session.",
                )
            )

    if not category_name:
        if require_complete_fields:
            issues.append(
                PostingValidationIssue(
                    code="missing_marketplace_category",
                    message="Marketplace category is required before posting.",
                )
            )
    elif category_name not in context.supported_categories:
        issues.append(
            PostingValidationIssue(
                code="unsupported_marketplace_category",
                message=f"Category '{marketplace_category}' is not supported for {marketplace}.",
            )
        )
    elif category_name not in context.implemented_categories:
        issues.append(
            PostingValidationIssue(
                code="unimplemented_marketplace_category",
                message=f"Category '{category_name}' is not implemented for {marketplace} posting yet.",
            )
        )

    if not price_value:
        if require_complete_fields:
            issues.append(
                PostingValidationIssue(
                    code="missing_marketplace_price",
                    message="Marketplace price is required before posting.",
                )
            )
    elif not _is_positive_decimal(price_value):
        issues.append(
            PostingValidationIssue(
                code="invalid_marketplace_price",
                message=f"Marketplace price '{price_value}' must be a positive number.",
            )
        )

    return tuple(issues)


def _is_positive_decimal(value: str) -> bool:
    try:
        return Decimal(str(value)) > 0
    except (InvalidOperation, ValueError):
        return False
