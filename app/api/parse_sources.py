from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException, Query, status

from app.queries.parse_sources import (
    ParseSourceConflictError,
    ParseSourceNotFoundError,
    create_parse_source,
    delete_parse_source,
    import_parse_sources_rows,
    list_parse_sources,
    update_parse_source,
)
from app.schemas.common import ErrorResponse
from app.schemas.parse_sources import (
    ParseSourceCreate,
    ParseSourceDelete,
    ParseSourceImportOut,
    ParseSourceImportRow,
    ParseSourceOut,
    ParseSourceUpdate,
)
from app.services.lolz.parsing import parse_links_text
from utils.logger import get_logger


router = APIRouter()
logger = get_logger(__name__)


@router.get(
    "",
    response_model=list[ParseSourceOut],
    summary="List parse sources",
)
async def get_parse_sources(
    platform: str | None = Query(None, description="Filter by platform key, for example instagram"),
    enabled: bool | None = Query(None, description="Filter by enabled state"),
) -> list[ParseSourceOut]:
    return [ParseSourceOut.model_validate(source) for source in await list_parse_sources(platform=platform, enabled=enabled)]


@router.post(
    "",
    response_model=ParseSourceOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create parse source",
    responses={400: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
async def post_parse_source(payload: ParseSourceCreate) -> ParseSourceOut:
    try:
        source = await create_parse_source(
            link=payload.link,
            notes=payload.notes,
            markup=payload.markup,
            enabled=payload.enabled,
        )
    except ParseSourceConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ParseSourceOut.model_validate(source)


@router.patch(
    "",
    response_model=ParseSourceOut,
    summary="Update parse source",
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
async def patch_parse_source(payload: ParseSourceUpdate) -> ParseSourceOut:
    try:
        source = await update_parse_source(
            current_link=payload.current_link,
            link=payload.link,
            notes=payload.notes,
            markup=payload.markup,
            enabled=payload.enabled,
        )
    except ParseSourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ParseSourceConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ParseSourceOut.model_validate(source)


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete parse source",
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def remove_parse_source(payload: ParseSourceDelete) -> None:
    try:
        await delete_parse_source(link=payload.link)
    except ParseSourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/import",
    response_model=ParseSourceImportOut,
    summary="Import parse sources from text file",
    responses={400: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
async def import_parse_sources(
    content: str = Body(
        ...,
        media_type="text/plain",
        description="Text file content with lines in url;markup format.",
    ),
) -> ParseSourceImportOut:
    parsed_links = parse_links_text(content)
    import_rows = [
        ParseSourceImportRow(link=link, markup=markup)
        for link, markup in parsed_links
    ]

    try:
        imported_count = await import_parse_sources_rows(import_rows)
    except ParseSourceConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    logger.info(
        "Imported parse sources: imported=%s",
        imported_count,
    )
    return ParseSourceImportOut(imported=imported_count)
