from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypedDict

from app.services.lolz.client import LolzClient
from app.services.lolz.scrapers.scraper_registry import create_scraper_for_url
from utils.logger import get_logger


ParseRow = dict[str, Any]
LinksWithMarkup = list[tuple[str, float]]


class LolzParseError(ValueError):
    """Base error for LOLZ parsing workflow."""


class LolzLinksFormatError(LolzParseError):
    """Raised when links text does not match the expected format."""


class LolzParseValidationError(LolzParseError):
    """Raised when parse arguments are invalid."""


class ParseResult(TypedDict):
    rows: list[ParseRow]
    new_item_ids: list[str]


def _validate_links_file_path(links_file: str) -> str:
    resolved_links_file = str(links_file).strip()
    if not resolved_links_file:
        raise LolzParseValidationError("Выберите файл со ссылками")
    return resolved_links_file


def _validate_token(token: str) -> str:
    resolved_token = str(token).strip()
    if not resolved_token:
        raise LolzParseValidationError("LOLZ API token is required")
    return resolved_token


def _validate_max_accounts_per_link(max_accounts_per_link: int | None) -> int | None:
    resolved_max_accounts_per_link = max_accounts_per_link
    if resolved_max_accounts_per_link is not None:
        if (
            isinstance(resolved_max_accounts_per_link, bool)
            or not isinstance(resolved_max_accounts_per_link, int)
        ):
            raise LolzParseValidationError(
                "max_accounts_per_link must be an integer"
            )
        if resolved_max_accounts_per_link < 1:
            raise LolzParseValidationError(
                "max_accounts_per_link must be greater than 0"
            )
    return resolved_max_accounts_per_link


def _validate_links_with_markup(
    links_with_markup: LinksWithMarkup,
) -> LinksWithMarkup:
    if not links_with_markup:
        raise LolzParseValidationError("No enabled parse sources configured")
    return links_with_markup


def _resolve_existing_item_ids(
    existing_item_ids: set[str] | None,
) -> set[str]:
    return set(existing_item_ids or ())


def _resolve_logger(logger: logging.Logger | None) -> logging.Logger:
    return get_logger(__name__) if logger is None else logger


def _resolve_client(token: str | None, client: LolzClient | None) -> LolzClient:
    if client is not None:
        return client
    return LolzClient(api_key=_validate_token(token or ""))


def parse_links_text(content: str) -> LinksWithMarkup:
    """Parse text content in `url;markup` format."""

    parsed: LinksWithMarkup = []
    for line_no, raw_line in enumerate(str(content or "").splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        if ";" not in line:
            raise LolzLinksFormatError(
                f"Invalid links format at line {line_no}: {line!r}. "
                "Expected: url;markup_percentage"
            )

        url, markup_raw = line.split(";", 1)
        url = url.strip()
        markup_raw = markup_raw.strip().replace(",", ".")

        if not url:
            raise LolzLinksFormatError(f"Empty URL at line {line_no}")

        try:
            markup = float(markup_raw)
        except ValueError as exc:
            raise LolzLinksFormatError(
                f"Invalid markup at line {line_no}: '{markup_raw}'"
            ) from exc

        parsed.append((url, markup))

    if not parsed:
        raise LolzLinksFormatError("Links file is empty")
    return parsed


def parse_links_file(links_path: str) -> LinksWithMarkup:
    """Load links from a file and parse them into URL-markup pairs."""

    path = Path(_validate_links_file_path(links_path))
    if not path.exists():
        raise FileNotFoundError(f"Links file not found: {links_path}")
    return parse_links_text(path.read_text(encoding="utf-8"))

def _parse_rows_with_detected_scrapers(
    links_with_markup: LinksWithMarkup,
    existing_item_ids: set[str],
    client: LolzClient,
    logger: logging.Logger,
    max_accounts_per_link: int | None,
    on_item_accepted: Callable[[str, ParseRow], None] | None = None,
) -> tuple[list[ParseRow], list[str]]:
    rows: list[ParseRow] = []
    new_item_ids: list[str] = []

    for url, markup in links_with_markup:
        scraper = create_scraper_for_url(url=url, client=client, logger=logger)
        scraper_rows, scraper_new_item_ids = scraper.parse_link(
            url=url,
            markup=markup,
            existing_item_ids=existing_item_ids,
            on_item_accepted=on_item_accepted,
            collect_rows=True,
            max_accounts_per_link=max_accounts_per_link,
        )
        rows.extend(scraper_rows)
        new_item_ids.extend(scraper_new_item_ids)

    return rows, new_item_ids

def parse_rows_once(
    links_file: str,
    token: str,
    existing_item_ids: set[str] | None = None,
    client: LolzClient | None = None,
    logger: logging.Logger | None = None,
    max_accounts_per_link: int | None = None,
    on_item_accepted: Callable[[str, ParseRow], None] | None = None,
) -> ParseResult:
    """Parse listing rows from a links file in one pass."""

    return parse_rows_from_links(
        links_with_markup=parse_links_file(links_file),
        token=token,
        existing_item_ids=existing_item_ids,
        client=client,
        logger=logger,
        max_accounts_per_link=max_accounts_per_link,
        on_item_accepted=on_item_accepted,
    )


def parse_rows_from_links(
    links_with_markup: LinksWithMarkup,
    token: str,
    existing_item_ids: set[str] | None = None,
    client: LolzClient | None = None,
    logger: logging.Logger | None = None,
    max_accounts_per_link: int | None = None,
    on_item_accepted: Callable[[str, ParseRow], None] | None = None,
) -> ParseResult:
    """Parse listing rows from in-memory links in one pass."""

    rows, new_item_ids = _parse_rows_with_detected_scrapers(
        links_with_markup=_validate_links_with_markup(links_with_markup),
        existing_item_ids=_resolve_existing_item_ids(existing_item_ids),
        client=_resolve_client(token=token, client=client),
        logger=_resolve_logger(logger),
        max_accounts_per_link=_validate_max_accounts_per_link(max_accounts_per_link),
        on_item_accepted=on_item_accepted,
    )
    return {"rows": rows, "new_item_ids": new_item_ids}
