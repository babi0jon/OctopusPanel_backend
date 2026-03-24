from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db_session
from app.queries.listings import list_parse_run_listings
from app.schemas.common import ErrorResponse
from app.schemas.parse_runs import ParseRunAssignmentOut, ParseRunAssignmentRequest
from app.schemas.posting import ParseRunListingBatchItemOut, ParseRunListingsBatchOut
from app.services.parse_run_assignment import assign_parse_run_listings
from app.shared_types import MarketplaceName


router = APIRouter()


@router.patch(
    "/{parse_run_id}/assignments",
    response_model=ParseRunAssignmentOut,
    summary="Auto-assign listings for a parse run",
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def assign_parse_run(
    parse_run_id: int,
    payload: ParseRunAssignmentRequest,
    db: AsyncSession = Depends(get_db_session),
) -> ParseRunAssignmentOut:
    try:
        summary = await assign_parse_run_listings(
            db,
            parse_run_id=parse_run_id,
            limit_per_account=payload.limit_per_account,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return ParseRunAssignmentOut(
        parse_run_id=summary.parse_run_id,
        limit_per_account=summary.limit_per_account,
        total_listings=summary.total_listings,
        assigned_listings=summary.assigned_listings,
        unassigned_listings=summary.unassigned_listings,
        accounts_available=summary.accounts_available,
        accounts_used=summary.accounts_used,
    )


@router.get(
    "/{parse_run_id}/listings",
    response_model=ParseRunListingsBatchOut,
    summary="List run listings for posting",
    responses={404: {"model": ErrorResponse}},
)
async def list_parse_run_batch(
    parse_run_id: int,
    marketplace: MarketplaceName = Query(..., description="Target marketplace: g2g or z2u."),
    db: AsyncSession = Depends(get_db_session),
) -> ParseRunListingsBatchOut:
    listings = await list_parse_run_listings(
        db,
        parse_run_id=parse_run_id,
        marketplace=marketplace.value,
    )
    if not listings:
        raise HTTPException(
            status_code=404,
            detail=f"No {marketplace.value} listings were found for parse run {parse_run_id}",
        )

    return ParseRunListingsBatchOut(
        parse_run_id=parse_run_id,
        marketplace=marketplace.value,
        total=len(listings),
        items=[
            ParseRunListingBatchItemOut(
                id=int(listing.id),
                batch_parse_run_id=parse_run_id,
                current_parse_run_id=int(listing.parse_run_id),
                source_item_id=str(listing.source_item_id).strip(),
                url=str(listing.url).strip(),
                title=str(listing.title).strip(),
                description=str(listing.description).strip(),
                price=str(listing.price).strip(),
                marketplace=marketplace.value,
                assigned_account=str(listing.assigned_account).strip(),
                marketplace_price=str(listing.marketplace_price).strip(),
                marketplace_category=str(listing.marketplace_category).strip(),
                status=listing.status,
                created_at=listing.created_at,
                synced_at=listing.synced_at,
            )
            for listing in listings
        ],
    )
