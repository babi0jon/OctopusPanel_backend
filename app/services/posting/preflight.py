from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ListingStatus
from app.queries.listings import POSTABLE_LISTING_STATUSES, list_parse_run_listings
from app.services.g2g.posters.poster_registry import KNOWN_CATEGORIES
from app.services.g2g.session_manager.profile_info import load_profile_infos as load_g2g_profile_infos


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
class PostingValidationAccountRow:
    username: str
    profile_id: str
    total_listings: int
    ready_listings: int
    invalid_listings: int


@dataclass(frozen=True)
class PostingValidationResult:
    parse_run_id: int
    ready_to_post: bool
    message: str
    total_listings: int
    eligible_listings: int
    ready_listings: int
    invalid_listings: int
    skipped_listings: int
    items: tuple[PostingValidationItem, ...]
    account_rows: tuple[PostingValidationAccountRow, ...]


@dataclass(frozen=True)
class ListingConfigurationCandidate:
    listing_id: int
    assigned_account: str
    marketplace_price: str
    marketplace_category: str


@dataclass(frozen=True)
class _MarketplaceValidationContext:
    configured_accounts: frozenset[str]
    accounts_with_cookie_file: frozenset[str]
    session_alive_by_account: dict[str, bool | None]
    supported_categories: frozenset[str]
    username_by_account: dict[str, str]


async def build_posting_validation(
    db: AsyncSession,
    *,
    parse_run_id: int,
) -> PostingValidationResult:
    listings = await list_parse_run_listings(
        db,
        parse_run_id=parse_run_id,
    )
    if not listings:
        raise ValueError(f"No listings were found for parse run {parse_run_id}")

    context = await _load_validation_context()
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
        message = f"No listings are eligible for posting in parse run {parse_run_id}."
    elif ready_to_post:
        message = f"{ready_listings} listing(s) are ready to post."
    else:
        message = f"Batch has {invalid_listings} blocking listing(s)."

    return PostingValidationResult(
        parse_run_id=parse_run_id,
        ready_to_post=ready_to_post,
        message=message,
        total_listings=len(listings),
        eligible_listings=eligible_listings,
        ready_listings=ready_listings,
        invalid_listings=invalid_listings,
        skipped_listings=skipped_listings,
        items=tuple(items),
        account_rows=_build_account_rows(items, context),
    )


async def validate_listing_configurations(
    candidates: list[ListingConfigurationCandidate],
) -> dict[int, tuple[PostingValidationIssue, ...]]:
    context = await _load_validation_context()

    results: dict[int, tuple[PostingValidationIssue, ...]] = {}
    for candidate in candidates:
        results[candidate.listing_id] = _validate_listing_values(
            assigned_account=str(candidate.assigned_account).strip(),
            marketplace_category=str(candidate.marketplace_category),
            marketplace_price=str(candidate.marketplace_price).strip(),
            context=context,
            require_complete_fields=False,
            require_runtime_checks=False,
        )
    return results


async def _load_validation_context() -> _MarketplaceValidationContext:
    profiles = await asyncio.to_thread(load_g2g_profile_infos)
    configured_accounts = frozenset(profile.seller_id for profile in profiles)
    accounts_with_cookie_file = frozenset(
        profile.seller_id
        for profile in profiles
        if profile.cookie_path.exists()
    )
    return _MarketplaceValidationContext(
        configured_accounts=configured_accounts,
        accounts_with_cookie_file=accounts_with_cookie_file,
        session_alive_by_account={},
        supported_categories=frozenset(KNOWN_CATEGORIES),
        username_by_account={
            profile.seller_id: str(profile.username or "").strip()
            for profile in profiles
        },
    )


def _build_account_rows(
    items: list[PostingValidationItem],
    context: _MarketplaceValidationContext,
) -> tuple[PostingValidationAccountRow, ...]:
    counts_by_account: dict[str, dict[str, int]] = {}

    for item in items:
        account_name = str(item.assigned_account).strip()
        if not account_name:
            continue

        counts = counts_by_account.setdefault(
            account_name,
            {
                "total": 0,
                "ready": 0,
                "invalid": 0,
            },
        )
        counts["total"] += 1
        if item.ready_to_post:
            counts["ready"] += 1
        elif item.eligible_for_posting:
            counts["invalid"] += 1

    return tuple(
        PostingValidationAccountRow(
            username=context.username_by_account.get(account_name, ""),
            profile_id=account_name,
            total_listings=counts["total"],
            ready_listings=counts["ready"],
            invalid_listings=counts["invalid"],
        )
        for account_name, counts in sorted(counts_by_account.items())
    )


def _validate_listing_values(
    *,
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
                message=f"Assigned account '{account_name}' is not configured.",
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
                message=f"Category '{marketplace_category}' is not supported for posting.",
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
