from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable, Iterator
from typing import Any, Literal
from urllib.parse import parse_qs, urlparse

from app.services.listingbuilder import build_description, build_marketplace_price, build_title
from app.services.listingbuilder.utils import _to_float
from app.services.lolz.client import (
    LolzClient,
    LolzConfigurationError,
    LolzMissingLotError,
    QueryParams,
)


class LolzSchemaError(RuntimeError):
    """Raised when LOLZ API payload has an unexpected schema."""


class BaseScraper:
    target_price_currency = "usd"
    search_path = ""
    builder_category = ""
    log_label = "Accounts"

    def __init__(self, client: LolzClient, logger: logging.Logger) -> None:
        self.client = client
        self.logger = logger

    @staticmethod
    def _params_from_url(url: str) -> dict[str, Any]:
        parsed = urlparse(url)
        raw_params = parse_qs(parsed.query, keep_blank_values=False)

        params: dict[str, Any] = {}
        for key, values in raw_params.items():
            if not values:
                continue
            params[key] = values if len(values) > 1 else values[0]
        return params

    @staticmethod
    def _extract_item_id(item: dict[str, Any]) -> str:
        return str(item.get("item_id", "")).strip()

    def _effective_params(self, url: str) -> QueryParams:
        params = self._params_from_url(url)
        params["currency"] = self.target_price_currency
        return params

    def _load_item_details(self, item_id: str) -> tuple[float, str, dict[str, Any]]:
        item_response = self.client.get_item(item_id=item_id, currency=self.target_price_currency)

        if not isinstance(item_response, dict):
            raise LolzSchemaError(
                f"Item {item_id}: item details response must be an object, got {type(item_response).__name__}"
            )

        item_data = item_response.get("item")
        if not isinstance(item_data, dict):
            raise LolzSchemaError(f"Item {item_id}: missing 'item' object in details response")

        price_currency = str(item_data.get("price_currency") or "").strip().lower()
        if price_currency != self.target_price_currency:
            raise LolzSchemaError(
                f"Item {item_id}: expected {self.target_price_currency} price, got {price_currency!r}"
            )

        detail_price = _to_float(item_data.get("price"))
        if detail_price is None:
            raise LolzSchemaError(f"Item {item_id}: USD price missing in item details")

        item_link = str(item_response.get("itemLink") or "").strip()
        if not item_link:
            raise LolzSchemaError(f"Item {item_id}: missing itemLink in details response")

        return detail_price, item_link, item_data

    @staticmethod
    def _merge_listing_item(item: dict[str, Any], detailed_item_data: dict[str, Any]) -> dict[str, Any]:
        listing_item = dict(item)
        listing_item.update(detailed_item_data)
        return listing_item

    def _build_listing_row(self, item_id: str, item: dict[str, Any], markup: float) -> dict[str, Any]:
        usd_price, listing_url, detailed_item_data = self._load_item_details(item_id)
        listing_item = self._merge_listing_item(item, detailed_item_data)
        listing_item["itemLink"] = listing_url

        return {
            "source_item_id": item_id,
            "url": listing_url,
            "title": build_title(listing_item, category_name=self.builder_category),
            "description": build_description(listing_item, category_name=self.builder_category),
            "price": usd_price,
            "assigned_account": "",
            "marketplace_price": build_marketplace_price(usd_price, markup),
            "marketplace_category": self.builder_category,
        }

    def _should_skip_item(self, item_id: str, item: dict[str, Any]) -> bool:
        _ = item_id, item
        return False

    def _consume_item(
        self,
        item: Any,
        markup: float,
        existing_item_ids: set[str],
        new_item_ids: list[str],
        rows: list[dict[str, Any]] | None,
        on_item_accepted: Callable[[str, dict[str, Any]], None] | None,
    ) -> Literal["accepted", "duplicate", "skipped"]:
        if not isinstance(item, dict):
            raise LolzSchemaError(
                f"{self.log_label} API payload contains non-object item: {type(item).__name__}"
            )

        item_id = self._extract_item_id(item)
        if not item_id:
            raise LolzSchemaError(f"{self.log_label} API payload contains item without item_id")

        if item_id in existing_item_ids:
            return "duplicate"

        if self._should_skip_item(item_id, item):
            return "skipped"

        try:
            row = self._build_listing_row(item_id=item_id, item=item, markup=markup)
        except LolzMissingLotError:
            self.logger.info(
                "Skipping missing LOLZ lot: item_id=%s category=%s",
                item_id,
                self.builder_category or self.log_label,
            )
            return "skipped"

        existing_item_ids.add(item_id)
        new_item_ids.append(item_id)
        if rows is not None:
            rows.append(row)

        if on_item_accepted is not None:
            on_item_accepted(item_id, row)

        return "accepted"

    def _consume_page_items(
        self,
        items: list[Any],
        markup: float,
        existing_item_ids: set[str],
        new_item_ids: list[str],
        rows: list[dict[str, Any]] | None,
        on_item_accepted: Callable[[str, dict[str, Any]], None] | None,
        max_new_accounts: int | None = None,
    ) -> tuple[int, int, int, bool]:
        accepted_count = 0
        duplicate_count = 0
        skipped_count = 0

        for item in items:
            if max_new_accounts is not None and accepted_count >= max_new_accounts:
                break

            item_status = self._consume_item(
                item=item,
                markup=markup,
                existing_item_ids=existing_item_ids,
                new_item_ids=new_item_ids,
                rows=rows,
                on_item_accepted=on_item_accepted,
            )
            if item_status == "duplicate":
                duplicate_count += 1
                continue
            if item_status == "skipped":
                skipped_count += 1
                continue
            if item_status == "accepted":
                accepted_count += 1

        limit_reached = max_new_accounts is not None and accepted_count >= max_new_accounts
        return accepted_count, duplicate_count, skipped_count, limit_reached

    def _fetch_page_items(self, params: QueryParams, page: int) -> tuple[list[Any], bool]:
        if not self.search_path:
            raise LolzConfigurationError("search_path is required for scraper")

        data = self.client.get_market_page(path=self.search_path, params=params, page=page)
        return self._validate_page_payload(data, page)

    def _should_fetch_next_page(self, *, pending_items: deque[Any], has_next_page: bool) -> bool:
        if not has_next_page:
            return False
        if not pending_items:
            return True
        return self.client.seconds_until_search_request() <= self.client.seconds_until_any_request()

    def _parse_link(
        self,
        index: int,
        links_total: int,
        url: str,
        markup: float,
        existing_item_ids: set[str],
        new_item_ids: list[str],
        rows: list[dict[str, Any]] | None,
        on_item_accepted: Callable[[str, dict[str, Any]], None] | None,
        on_page_fetched: Callable[[dict[str, Any]], None] | None,
        max_accounts_per_link: int | None,
    ) -> tuple[int, int, int]:
        params = self._effective_params(url)
        self.logger.info(f"[{index}/{links_total}] Fetching {self.log_label}: {url}")

        total_items_for_link = 0
        total_accepted_for_link = 0
        duplicates_for_link = 0
        skipped_for_link = 0
        stop_reason = "source_exhausted"
        next_page = 1
        has_next_page = True
        pending_items: deque[Any] = deque()

        while pending_items or has_next_page:
            if max_accounts_per_link is not None:
                remaining_accounts_for_link = max_accounts_per_link - total_accepted_for_link
                if remaining_accounts_for_link <= 0:
                    stop_reason = f"max_accounts_per_link_reached({max_accounts_per_link})"
                    break

            if self._should_fetch_next_page(pending_items=pending_items, has_next_page=has_next_page):
                page = next_page
                items, has_next_page = self._fetch_page_items(params=params, page=page)
                next_page += 1
                pending_items.extend(items)
                total_items_for_link += len(items)
                self.logger.info(f"[{index}/{links_total}] Page {page}: fetched {len(items)} items")

                if on_page_fetched is not None:
                    on_page_fetched(
                        {
                            "link_index": index,
                            "links_total": links_total,
                            "url": url,
                            "page": page,
                            "fetched": len(items),
                            "accepted_total": total_accepted_for_link,
                            "has_next": has_next_page,
                            "limit_reached": False,
                        }
                    )
                continue

            item_status = self._consume_item(
                item=pending_items.popleft(),
                markup=markup,
                existing_item_ids=existing_item_ids,
                new_item_ids=new_item_ids,
                rows=rows,
                on_item_accepted=on_item_accepted,
            )
            if item_status == "duplicate":
                duplicates_for_link += 1
                continue
            if item_status == "skipped":
                skipped_for_link += 1
                continue
            if item_status == "accepted":
                total_accepted_for_link += 1

        self.logger.info(
            f"[{index}/{links_total}] Completed: fetched {total_items_for_link}, "
            f"accepted {total_accepted_for_link}, duplicates {duplicates_for_link}, "
            f"skipped {skipped_for_link}, "
            f"stop_reason {stop_reason}"
        )
        return total_items_for_link, duplicates_for_link, skipped_for_link

    def _validate_page_payload(self, data: dict[str, Any], page: int) -> tuple[list[Any], bool]:
        if "items" not in data or "hasNextPage" not in data:
            raise LolzSchemaError(
                f"{self.log_label} API payload is missing required fields on request page {page}"
            )

        items = data.get("items")
        has_next = data.get("hasNextPage")

        if not isinstance(items, list):
            raise LolzSchemaError(
                f"{self.log_label} API payload has invalid 'items' type on page {page}: "
                f"{type(items).__name__}"
            )

        if not isinstance(has_next, bool):
            raise LolzSchemaError(
                f"{self.log_label} API payload has invalid 'hasNextPage' type on page {page}: "
                f"{type(has_next).__name__}"
            )

        response_page_raw = data.get("page")
        if response_page_raw is not None:
            try:
                int(response_page_raw)
            except (TypeError, ValueError) as exc:
                raise LolzSchemaError(
                    f"{self.log_label} API payload has invalid 'page' value on page {page}: "
                    f"{response_page_raw!r}"
                ) from exc

        return items, has_next

    def _iter_pages(self, params: QueryParams) -> Iterator[tuple[int, list[Any], bool]]:
        page = 1
        while True:
            items, has_next = self._fetch_page_items(params=params, page=page)
            yield page, items, has_next

            if not has_next:
                break
            page += 1

    @staticmethod
    def _validate_max_accounts_per_link(max_accounts_per_link: int | None) -> int | None:
        if max_accounts_per_link is not None:
            if isinstance(max_accounts_per_link, bool) or not isinstance(max_accounts_per_link, int):
                raise ValueError("max_accounts_per_link must be an integer")
            if max_accounts_per_link < 1:
                raise ValueError("max_accounts_per_link must be greater than 0")
        return max_accounts_per_link

    def _log_parse_summary(
        self,
        total_fetched: int,
        new_item_ids: list[str],
        total_duplicates: int,
        total_skipped: int,
    ) -> None:
        self.logger.info(f"Fetched accounts total: {total_fetched}")
        self.logger.info(f"New accounts: {len(new_item_ids)}")
        self.logger.info(f"Skipped duplicates from base: {total_duplicates}")
        self.logger.info(f"Skipped unsupported items: {total_skipped}")

    def parse_link(
        self,
        *,
        url: str,
        markup: float,
        existing_item_ids: set[str],
        on_item_accepted: Callable[[str, dict[str, Any]], None] | None = None,
        on_page_fetched: Callable[[dict[str, Any]], None] | None = None,
        collect_rows: bool = True,
        max_accounts_per_link: int | None = None,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        resolved_max_accounts_per_link = self._validate_max_accounts_per_link(max_accounts_per_link)

        rows: list[dict[str, Any]] = []
        rows_target: list[dict[str, Any]] | None = rows if collect_rows else None
        new_item_ids: list[str] = []
        total_fetched, total_duplicates, total_skipped = self._parse_link(
            index=1,
            links_total=1,
            url=url,
            markup=markup,
            existing_item_ids=existing_item_ids,
            new_item_ids=new_item_ids,
            rows=rows_target,
            on_item_accepted=on_item_accepted,
            on_page_fetched=on_page_fetched,
            max_accounts_per_link=resolved_max_accounts_per_link,
        )
        self._log_parse_summary(total_fetched, new_item_ids, total_duplicates, total_skipped)
        return rows, new_item_ids

    def parse(
        self,
        links_with_markup: list[tuple[str, float]],
        existing_item_ids: set[str],
        on_item_accepted: Callable[[str, dict[str, Any]], None] | None = None,
        on_page_fetched: Callable[[dict[str, Any]], None] | None = None,
        collect_rows: bool = True,
        max_accounts_per_link: int | None = None,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        resolved_max_accounts_per_link = self._validate_max_accounts_per_link(max_accounts_per_link)

        rows: list[dict[str, Any]] = []
        rows_target: list[dict[str, Any]] | None = rows if collect_rows else None
        new_item_ids: list[str] = []
        total_fetched = 0
        total_duplicates = 0
        total_skipped = 0
        links_total = len(links_with_markup)

        for index, (url, markup) in enumerate(links_with_markup, 1):
            fetched_for_link, duplicates_for_link, skipped_for_link = self._parse_link(
                index=index,
                links_total=links_total,
                url=url,
                markup=markup,
                existing_item_ids=existing_item_ids,
                new_item_ids=new_item_ids,
                rows=rows_target,
                on_item_accepted=on_item_accepted,
                on_page_fetched=on_page_fetched,
                max_accounts_per_link=resolved_max_accounts_per_link,
            )
            total_fetched += fetched_for_link
            total_duplicates += duplicates_for_link
            total_skipped += skipped_for_link

        self._log_parse_summary(total_fetched, new_item_ids, total_duplicates, total_skipped)
        return rows, new_item_ids
