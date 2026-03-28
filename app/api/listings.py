from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db_session
from app.models import Listing, ListingStatus
from app.queries.listings import (
    get_listing_by_id,
    get_listings_by_ids,
    list_listings_page,
    update_listing_by_id,
    update_listings_bulk,
)
from app.schemas.common import ErrorResponse
from app.schemas.listings import (
    ListingBulkUpdateRequest,
    ListingOut,
    ListingsPageOut,
    ListingUpdate,
)
from app.services.posting import ListingConfigurationCandidate, validate_listing_configurations
from app.shared_types import MarketplaceName


router = APIRouter()


@router.get(
    "",
    response_model=ListingsPageOut,
    summary="List listings",
    description="Return paginated listings with optional marketplace and status filters.",
)
async def list_listings(
    page: int = Query(1, ge=1, description="Page number, starting from 1."),
    page_size: int = Query(50, ge=1, le=500, description="Number of listings to return per page."),
    marketplace: MarketplaceName | None = Query(None, description="Filter by marketplace: g2g or z2u."),
    status: ListingStatus | None = Query(None, description="Filter by listing status."),
    parse_run_id: int | None = Query(None, ge=1, description="Filter by parse run id."),
    db: AsyncSession = Depends(get_db_session),
) -> ListingsPageOut:
    items, total = await list_listings_page(
        db,
        page=page,
        page_size=page_size,
        marketplace=marketplace.value if marketplace else None,
        status=status.value if status else None,
        parse_run_id=parse_run_id,
    )

    listing_items: list[ListingOut] = [cast(ListingOut, ListingOut.model_validate(item)) for item in items]

    return ListingsPageOut(
        items=listing_items,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch(
    "/bulk",
    response_model=list[ListingOut],
    summary="Bulk update listings",
    description="Partially update multiple listings by their stable numeric ids.",
    responses={404: {"model": ErrorResponse}},
)
async def bulk_update_listings(
    payload: ListingBulkUpdateRequest,
    db: AsyncSession = Depends(get_db_session),
) -> list[ListingOut]:
    updates_by_id = [
        (item.id, _build_listing_updates(item))
        for item in payload.items
    ]

    existing_listings = await get_listings_by_ids(
        db,
        listing_ids=[listing_id for listing_id, _ in updates_by_id],
    )
    existing_listings_by_id = {int(listing.id): listing for listing in existing_listings}
    missing_listing_ids = [listing_id for listing_id, _ in updates_by_id if listing_id not in existing_listings_by_id]
    if missing_listing_ids:
        missing = ", ".join(str(listing_id) for listing_id in missing_listing_ids)
        raise HTTPException(status_code=404, detail=f"Listings not found: {missing}")

    await _validate_listing_update_candidates(
        [
            _build_listing_configuration_candidate(
                listing=existing_listings_by_id[listing_id],
                updates=updates,
            )
            for listing_id, updates in updates_by_id
        ]
    )

    try:
        listings = await update_listings_bulk(
            db,
            items=updates_by_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return [cast(ListingOut, ListingOut.model_validate(listing)) for listing in listings]


@router.patch(
    "/{listing_id}",
    response_model=ListingOut,
    summary="Update a listing",
    description="Partially update a listing by its stable numeric id.",
    responses={404: {"model": ErrorResponse}},
)
async def update_listing(
    listing_id: int,
    payload: ListingUpdate,
    db: AsyncSession = Depends(get_db_session),
) -> ListingOut:
    updates = _build_listing_updates(payload)
    existing_listing = await get_listing_by_id(db, listing_id=listing_id)
    if existing_listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")

    await _validate_listing_update_candidates(
        [_build_listing_configuration_candidate(listing=existing_listing, updates=updates)]
    )

    listing = await update_listing_by_id(
        db,
        listing_id=listing_id,
        updates=updates,
    )
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")

    return cast(ListingOut, ListingOut.model_validate(listing))


def _build_listing_updates(payload: ListingUpdate) -> dict[str, object]:
    updates = payload.model_dump(exclude_unset=True)
    updates.pop("id", None)
    for key in ("assigned_account", "marketplace_price"):
        if key in updates:
            updates[key] = str(updates[key]).strip()
    if "marketplace_category" in updates:
        updates["marketplace_category"] = str(updates["marketplace_category"])
    if "status" in updates:
        updates["status"] = cast(ListingStatus, updates["status"]).value
    if "marketplace" in updates:
        updates["marketplace"] = cast(MarketplaceName, updates["marketplace"]).value
    return updates


def _build_listing_configuration_candidate(
    *,
    listing: Listing,
    updates: dict[str, object],
) -> ListingConfigurationCandidate:
    return ListingConfigurationCandidate(
        listing_id=int(listing.id),
        marketplace=str(updates.get("marketplace", listing.marketplace)),
        assigned_account=str(updates.get("assigned_account", listing.assigned_account)).strip(),
        marketplace_price=str(updates.get("marketplace_price", listing.marketplace_price)).strip(),
        marketplace_category=str(updates.get("marketplace_category", listing.marketplace_category)),
    )


async def _validate_listing_update_candidates(candidates: list[ListingConfigurationCandidate]) -> None:
    validation_results = await validate_listing_configurations(candidates)
    messages: list[str] = []
    for candidate in candidates:
        issues = validation_results.get(candidate.listing_id, ())
        if not issues:
            continue
        joined_issues = "; ".join(issue.message for issue in issues)
        messages.append(f"Listing {candidate.listing_id}: {joined_issues}")

    if messages:
        raise HTTPException(status_code=400, detail=" | ".join(messages))
