from __future__ import annotations

from fastapi.responses import JSONResponse

from app.schemas.posting import (
    PostingValidationIssueOut,
    PostingValidationItemOut,
    PostingValidationResponse,
    PostingValidationSummaryOut,
)
from app.services.posting import PostingValidationResult


def build_validation_response(validation: PostingValidationResult) -> PostingValidationResponse:
    return PostingValidationResponse(
        parse_run_id=validation.parse_run_id,
        marketplace=validation.marketplace,
        ready_to_post=validation.ready_to_post,
        message=validation.message,
        summary=PostingValidationSummaryOut(
            total_listings=validation.total_listings,
            eligible_listings=validation.eligible_listings,
            ready_listings=validation.ready_listings,
            invalid_listings=validation.invalid_listings,
            skipped_listings=validation.skipped_listings,
        ),
        items=[
            PostingValidationItemOut(
                listing_id=item.listing_id,
                source_item_id=item.source_item_id,
                title=item.title,
                status=item.status,
                assigned_account=item.assigned_account,
                marketplace_price=item.marketplace_price,
                marketplace_category=item.marketplace_category,
                eligible_for_posting=item.eligible_for_posting,
                ready_to_post=item.ready_to_post,
                issues=[
                    PostingValidationIssueOut(code=issue.code, message=issue.message)
                    for issue in item.issues
                ],
            )
            for item in validation.items
        ],
    )


def build_validation_error_response(validation: PostingValidationResult) -> JSONResponse:
    payload = build_validation_response(validation)
    return JSONResponse(status_code=400, content=payload.model_dump(mode="json"))
