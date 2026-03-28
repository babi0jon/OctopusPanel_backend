from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_maker
from app.models import Listing, ListingStatus, ParseRunListing
from app.shared_types import (
    DEFAULT_MARKETPLACE,
    G2G_MARKETPLACE,
    MarketplaceListingData,
    normalize_marketplace_name,
)


POSTABLE_LISTING_STATUSES = (ListingStatus.parsed, ListingStatus.failed)
MINECRAFT_ROW_DEFAULTS: dict[str, object] = {
    "minecraft_id": "",
    "minecraft_nickname": "",
    "minecraft_nickname_length": 0,
    "minecraft_country": "",
    "minecraft_java": 0,
    "minecraft_bedrock": 0,
    "minecraft_can_change_nickname": 0,
    "minecraft_next_username_change_at": 0,
    "minecraft_created_at": 0,
    "minecraft_hypixel_rank": "",
    "minecraft_hypixel_level": 0,
    "minecraft_hypixel_achievement": 0,
    "minecraft_hypixel_last_login": 0,
    "minecraft_hypixel_ban": 0,
    "minecraft_hypixel_ban_reason": "",
    "minecraft_hypixel_skyblock_level": 0,
    "minecraft_hypixel_skyblock_net_worth": 0,
    "minecraft_hypixel_skyblock_api_enabled": 0,
    "minecraft_dungeons": 0,
    "minecraft_legends": 0,
    "minecraft_capes_count": 0,
    "minecraft_subscription_name": "",
    "minecraft_subscription_ends": 0,
    "minecraft_subscription_auto_renew": 0,
    "minecraft_email_reset_date": 0,
    "minecraft_minecoins": 0,
    "minecraft_has_paid_license": False,
}


async def list_listings_page(
    db: AsyncSession,
    *,
    page: int,
    page_size: int,
    marketplace: str | None,
    status: str | None,
    parse_run_id: int | None,
) -> tuple[list[Listing], int]:
    count_statement = _build_listings_count_statement(
        marketplace=marketplace,
        status=status,
        parse_run_id=parse_run_id,
    )
    total = int((await db.execute(count_statement)).scalar_one())

    statement = _build_listings_select_statement(
        marketplace=marketplace,
        status=status,
        parse_run_id=parse_run_id,
    )
    if parse_run_id is not None:
        statement = statement.order_by(Listing.id.asc())
    else:
        statement = statement.order_by(Listing.created_at.desc(), Listing.id.desc())
    statement = statement.offset((page - 1) * page_size).limit(page_size)
    items = list((await db.execute(statement)).scalars().all())
    return items, total


async def get_listing_by_id(db: AsyncSession, *, listing_id: int) -> Listing | None:
    statement = select(Listing).where(Listing.id == listing_id)
    return (await db.execute(statement)).scalar_one_or_none()


async def get_listings_by_ids(db: AsyncSession, *, listing_ids: list[int]) -> list[Listing]:
    if not listing_ids:
        return []

    statement = select(Listing).where(Listing.id.in_(listing_ids)).order_by(Listing.id.asc())
    return list((await db.execute(statement)).scalars().all())


async def list_parse_run_listings(
    db: AsyncSession,
    *,
    parse_run_id: int,
    marketplace: str | None,
) -> list[Listing]:
    statement = select(Listing).join(
        ParseRunListing,
        ParseRunListing.listing_id == Listing.id,
    ).where(
        ParseRunListing.parse_run_id == parse_run_id,
    )
    marketplace_clause = _build_marketplace_clause(marketplace)
    if marketplace_clause is not None:
        statement = statement.where(marketplace_clause)
    statement = statement.order_by(Listing.id.asc())
    return list((await db.execute(statement)).scalars().all())


async def update_listing_by_id(
    db: AsyncSession,
    *,
    listing_id: int,
    updates: dict[str, Any],
) -> Listing | None:
    statement = select(Listing).where(Listing.id == listing_id)
    listing = (await db.execute(statement)).scalar_one_or_none()
    if listing is None:
        return None

    for key, value in updates.items():
        setattr(listing, key, value)
    listing.synced_at = _utc_now_naive()

    await db.commit()
    await db.refresh(listing)
    return listing


async def update_listings_bulk(
    db: AsyncSession,
    *,
    items: list[tuple[int, dict[str, Any]]],
) -> list[Listing]:
    if not items:
        return []

    seen_listing_ids: set[int] = set()
    duplicate_listing_ids: list[int] = []
    listing_ids: list[int] = []
    for listing_id, _ in items:
        if listing_id in seen_listing_ids:
            duplicate_listing_ids.append(listing_id)
            continue
        seen_listing_ids.add(listing_id)
        listing_ids.append(listing_id)

    if duplicate_listing_ids:
        duplicates = ", ".join(str(listing_id) for listing_id in sorted(set(duplicate_listing_ids)))
        raise ValueError(f"Duplicate listing ids are not allowed in bulk updates: {duplicates}")

    statement = select(Listing).where(Listing.id.in_(listing_ids))
    listings = list((await db.execute(statement)).scalars().all())
    listings_by_id = {int(listing.id): listing for listing in listings}
    missing_listing_ids = [listing_id for listing_id in listing_ids if listing_id not in listings_by_id]
    if missing_listing_ids:
        missing = ", ".join(str(listing_id) for listing_id in missing_listing_ids)
        raise LookupError(f"Listings not found: {missing}")

    synced_at = _utc_now_naive()
    ordered_listings: list[Listing] = []
    for listing_id, updates in items:
        listing = listings_by_id[listing_id]
        for key, value in updates.items():
            setattr(listing, key, value)
        listing.synced_at = synced_at
        ordered_listings.append(listing)

    await db.commit()
    for listing in ordered_listings:
        await db.refresh(listing)
    return ordered_listings


async def persist_parse_results(*, parse_run_id: int, rows: list[dict[str, Any]]) -> tuple[int, int]:
    async with async_session_maker() as session:
        source_item_ids = {
            str(row.get("source_item_id") or row.get("item_id") or "").strip()
            for row in rows
            if str(row.get("source_item_id") or row.get("item_id") or "").strip()
        }
        existing_by_source_item_id: dict[str, Listing] = {}
        if source_item_ids:
            statement = select(Listing).where(Listing.source_item_id.in_(source_item_ids))
            existing_rows = (await session.execute(statement)).scalars().all()
            existing_by_source_item_id = {
                str(listing.source_item_id).strip(): listing
                for listing in existing_rows
                if str(listing.source_item_id).strip()
            }

        created_count = 0
        updated_count = 0
        now = _utc_now_naive()
        touched_listings_by_source_item_id: dict[str, Listing] = {}

        for row in rows:
            source_item_id = str(row.get("source_item_id") or row.get("item_id") or "").strip()
            if not source_item_id:
                raise ValueError("source_item_id is required for persisted listings")

            normalized_row = _normalize_listing_row(row=row)
            existing_listing = existing_by_source_item_id.get(source_item_id)
            if existing_listing is None:
                existing_listing = Listing(
                    parse_run_id=parse_run_id,
                    **normalized_row,
                    status=ListingStatus.parsed,
                    synced_at=now,
                )
                session.add(existing_listing)
                existing_by_source_item_id[source_item_id] = existing_listing
                created_count += 1
            else:
                for key, value in normalized_row.items():
                    setattr(existing_listing, key, value)
                existing_listing.parse_run_id = parse_run_id
                if existing_listing.status != ListingStatus.posted:
                    existing_listing.status = ListingStatus.parsed
                existing_listing.synced_at = now
                updated_count += 1

            touched_listings_by_source_item_id[source_item_id] = existing_listing

        await session.flush()

        touched_listing_ids = [
            int(listing.id)
            for listing in touched_listings_by_source_item_id.values()
        ]
        existing_linked_listing_ids: set[int] = set()
        if touched_listing_ids:
            existing_linked_listing_ids = set(
                (
                    await session.execute(
                        select(ParseRunListing.listing_id).where(
                            ParseRunListing.parse_run_id == parse_run_id,
                            ParseRunListing.listing_id.in_(touched_listing_ids),
                        )
                    )
                ).scalars().all()
            )

        for listing in touched_listings_by_source_item_id.values():
            listing_id = int(listing.id)
            if listing_id in existing_linked_listing_ids:
                continue
            session.add(ParseRunListing(parse_run_id=parse_run_id, listing_id=listing_id))

        await session.commit()
        return created_count, updated_count


async def load_postable_marketplace_listings(
    *,
    marketplace: str,
    parse_run_id: int,
) -> tuple[list[MarketplaceListingData], str]:
    normalized_marketplace = normalize_marketplace_name(marketplace, default=DEFAULT_MARKETPLACE)
    async with async_session_maker() as session:
        statement = select(Listing).join(
            ParseRunListing,
            ParseRunListing.listing_id == Listing.id,
        ).where(
            ParseRunListing.parse_run_id == parse_run_id,
            Listing.status.in_(POSTABLE_LISTING_STATUSES),
            func.trim(Listing.assigned_account) != "",
        )
        marketplace_clause = _build_marketplace_clause(normalized_marketplace)
        if marketplace_clause is not None:
            statement = statement.where(marketplace_clause)
        statement = statement.order_by(Listing.id.asc())
        listings = list((await session.execute(statement)).scalars().all())

    if not listings:
        raise ValueError(
            f"No {normalized_marketplace} listings are assigned for parse run {parse_run_id}"
        )

    source_label = f"parse run {parse_run_id} ({normalized_marketplace})"
    return [
        MarketplaceListingData(
            listing_id=int(listing.id),
            source_file=source_label,
            row_number=index,
            source_item_id=str(listing.source_item_id).strip(),
            url=str(listing.url).strip(),
            title=str(listing.title).strip(),
            description=str(listing.description).strip(),
            parse_run_id=parse_run_id,
            price=str(listing.price).strip(),
            marketplace=normalize_marketplace_name(listing.marketplace, default=DEFAULT_MARKETPLACE),
            assigned_account=str(listing.assigned_account).strip(),
            marketplace_price=str(listing.marketplace_price).strip(),
            marketplace_category=str(listing.marketplace_category).strip(),
            minecraft_id=str(listing.minecraft_id).strip(),
            minecraft_nickname=str(listing.minecraft_nickname).strip(),
            minecraft_nickname_length=int(listing.minecraft_nickname_length),
            minecraft_country=str(listing.minecraft_country).strip(),
            minecraft_java=int(listing.minecraft_java),
            minecraft_bedrock=int(listing.minecraft_bedrock),
            minecraft_can_change_nickname=int(listing.minecraft_can_change_nickname),
            minecraft_next_username_change_at=int(listing.minecraft_next_username_change_at),
            minecraft_created_at=int(listing.minecraft_created_at),
            minecraft_hypixel_rank=str(listing.minecraft_hypixel_rank).strip(),
            minecraft_hypixel_level=int(listing.minecraft_hypixel_level),
            minecraft_hypixel_achievement=int(listing.minecraft_hypixel_achievement),
            minecraft_hypixel_last_login=int(listing.minecraft_hypixel_last_login),
            minecraft_hypixel_ban=int(listing.minecraft_hypixel_ban),
            minecraft_hypixel_ban_reason=str(listing.minecraft_hypixel_ban_reason).strip(),
            minecraft_hypixel_skyblock_level=int(listing.minecraft_hypixel_skyblock_level),
            minecraft_hypixel_skyblock_net_worth=int(listing.minecraft_hypixel_skyblock_net_worth),
            minecraft_hypixel_skyblock_api_enabled=int(listing.minecraft_hypixel_skyblock_api_enabled),
            minecraft_dungeons=int(listing.minecraft_dungeons),
            minecraft_legends=int(listing.minecraft_legends),
            minecraft_capes_count=int(listing.minecraft_capes_count),
            minecraft_subscription_name=str(listing.minecraft_subscription_name).strip(),
            minecraft_subscription_ends=int(listing.minecraft_subscription_ends),
            minecraft_subscription_auto_renew=int(listing.minecraft_subscription_auto_renew),
            minecraft_email_reset_date=int(listing.minecraft_email_reset_date),
            minecraft_minecoins=int(listing.minecraft_minecoins),
            minecraft_has_paid_license=bool(listing.minecraft_has_paid_license),
        )
        for index, listing in enumerate(listings, start=1)
    ], source_label


async def load_postable_g2g_listings(*, parse_run_id: int) -> tuple[list[MarketplaceListingData], str]:
    return await load_postable_marketplace_listings(
        marketplace=G2G_MARKETPLACE,
        parse_run_id=parse_run_id,
    )


async def get_listing_statuses_by_source_item_ids(
    *,
    source_item_ids: set[str],
) -> dict[str, ListingStatus]:
    normalized_source_item_ids = {
        str(source_item_id).strip()
        for source_item_id in source_item_ids
        if str(source_item_id).strip()
    }
    if not normalized_source_item_ids:
        return {}

    async with async_session_maker() as session:
        statement = select(Listing.source_item_id, Listing.status).where(
            Listing.source_item_id.in_(normalized_source_item_ids)
        )
        rows = (await session.execute(statement)).all()

    return {
        str(source_item_id).strip(): status
        for source_item_id, status in rows
    }


async def apply_posting_outcomes(outcomes: list[dict[str, Any]]) -> None:
    listing_ids = {
        int(outcome["listing_id"])
        for outcome in outcomes
        if outcome.get("listing_id") is not None
    }
    if not listing_ids:
        return

    async with async_session_maker() as session:
        statement = select(Listing).where(Listing.id.in_(listing_ids))
        listings = (await session.execute(statement)).scalars().all()
        listings_by_id = {int(listing.id): listing for listing in listings}

        for outcome in outcomes:
            raw_listing_id = outcome.get("listing_id")
            if raw_listing_id is None:
                continue

            listing = listings_by_id.get(int(raw_listing_id))
            if listing is None:
                continue

            marketplace = outcome.get("marketplace")
            if marketplace is not None:
                listing.marketplace = str(marketplace)
            listing.status = ListingStatus(str(outcome["status"]).strip().lower())
            listing.synced_at = _utc_now_naive()

        await session.commit()


async def count_listings_for_parse_run(*, parse_run_id: int) -> int:
    async with async_session_maker() as session:
        statement = select(func.count()).select_from(ParseRunListing).where(ParseRunListing.parse_run_id == parse_run_id)
        return int((await session.execute(statement)).scalar_one())


async def delete_listings_by_source_item_ids(source_item_ids: set[str]) -> int:
    normalized_source_item_ids = {
        str(source_item_id).strip()
        for source_item_id in source_item_ids
        if str(source_item_id).strip()
    }
    if not normalized_source_item_ids:
        return 0

    async with async_session_maker() as session:
        listing_ids = list(
            (
                await session.execute(
                    select(Listing.id).where(Listing.source_item_id.in_(normalized_source_item_ids))
                )
            ).scalars().all()
        )
        if not listing_ids:
            return 0

        await session.execute(delete(ParseRunListing).where(ParseRunListing.listing_id.in_(listing_ids)))
        result = await session.execute(delete(Listing).where(Listing.id.in_(listing_ids)))
        await session.commit()
        result_with_rowcount: Any = result
        rowcount = getattr(result_with_rowcount, "rowcount", None)
        return int(rowcount or 0)


def _build_listings_select_statement(
    *,
    marketplace: str | None,
    status: str | None,
    parse_run_id: int | None,
):
    statement = select(Listing)
    if parse_run_id is not None:
        statement = statement.join(ParseRunListing, ParseRunListing.listing_id == Listing.id).where(
            ParseRunListing.parse_run_id == parse_run_id
        )
    return _apply_listing_filters(statement, marketplace=marketplace, status=status)


def _build_listings_count_statement(
    *,
    marketplace: str | None,
    status: str | None,
    parse_run_id: int | None,
):
    statement = select(func.count()).select_from(Listing)
    if parse_run_id is not None:
        statement = statement.join(ParseRunListing, ParseRunListing.listing_id == Listing.id).where(
            ParseRunListing.parse_run_id == parse_run_id
        )
    return _apply_listing_filters(statement, marketplace=marketplace, status=status)


def _apply_listing_filters(
    statement,
    *,
    marketplace: str | None,
    status: str | None,
):
    marketplace_clause = _build_marketplace_clause(marketplace)
    if marketplace_clause is not None:
        statement = statement.where(marketplace_clause)
    if status:
        statement = statement.where(Listing.status == ListingStatus(status))
    return statement


def _build_marketplace_clause(marketplace: str | None):
    normalized_marketplace = normalize_marketplace_name(marketplace)
    if not normalized_marketplace:
        return None
    if normalized_marketplace == G2G_MARKETPLACE:
        return or_(Listing.marketplace == "", Listing.marketplace == G2G_MARKETPLACE)
    return Listing.marketplace == normalized_marketplace


def _normalize_listing_row(*, row: dict[str, Any]) -> dict[str, Any]:
    normalized_marketplace = normalize_marketplace_name(
        row.get("marketplace") or row.get("Marketplace") or row.get("g2g_id"),
        default=DEFAULT_MARKETPLACE,
    )
    return {
        "source_item_id": str(row.get("source_item_id") or row.get("item_id") or "").strip(),
        "url": str(row.get("url") or "").strip(),
        "title": str(row.get("title") or "").strip(),
        "description": str(row.get("description") or "").strip(),
        "price": str(row.get("price") or "").strip(),
        "assigned_account": str(row.get("assigned_account") or "").strip(),
        "marketplace": normalized_marketplace,
        "marketplace_price": str(
            row.get("marketplace_price") or row.get("Marketplace Price") or row.get("G2G Price") or ""
        ).strip(),
        "marketplace_category": str(
            row.get("marketplace_category") or row.get("Marketplace_category") or row.get("G2G_category") or ""
        ).strip(),
        **_normalize_minecraft_row(row),
    }


def _utc_now_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _normalize_minecraft_row(row: dict[str, Any]) -> dict[str, Any]:
    normalized_row: dict[str, Any] = {}
    for field_name, default_value in MINECRAFT_ROW_DEFAULTS.items():
        raw_value = row.get(field_name, default_value)
        if isinstance(default_value, bool):
            normalized_row[field_name] = bool(raw_value)
        elif isinstance(default_value, int):
            try:
                normalized_row[field_name] = int(raw_value)
            except (TypeError, ValueError):
                normalized_row[field_name] = default_value
        else:
            normalized_row[field_name] = str(raw_value or "").strip()
    return normalized_row
