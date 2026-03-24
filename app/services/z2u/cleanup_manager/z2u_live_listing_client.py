from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlencode

from app.services.z2u.poster.common import preview, read_text, response_status, try_json_from_text
from app.services.z2u.poster.instagram.config import INSTAGRAM_LISTING_TEMPLATE
from app.services.z2u.session_manager.profile_info import Z2UProfileInfo
from app.services.z2u.session_manager.session import Z2U_BASE_URL, Z2U_EMULATION, Z2USession
from utils.logger import get_logger


logger = get_logger(__name__)
LISTING_ID_RE = re.compile(r"\[\s*Offer\s*ID\s*:\s*(\d+)\s*\]", re.IGNORECASE)
DELETE_REQUEST_DELAY_SEC = 5.0


@dataclass(slots=True, frozen=True)
class Z2UManageListTarget:
    service_id: int
    game_id: int
    category_name: str


@dataclass(slots=True, frozen=True)
class Z2ULiveListing:
    listing_id: str
    title: str
    lolz_item_id: str
    page_number: int
    category_name: str


class _ManageListParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[tuple[str, str]] = []
        self._current_row_id: str | None = None
        self._current_row_depth = 0
        self._current_title_parts: list[str] = []
        self._title_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {str(key): "" if value is None else str(value) for key, value in attrs}
        class_tokens = set(attr_map.get("class", "").split())

        if self._current_row_id is None and tag == "div" and "div-table-row" in class_tokens:
            candidate_id = attr_map.get("data", "").strip()
            if candidate_id.isdigit():
                self._current_row_id = candidate_id
                self._current_row_depth = 1
                self._current_title_parts = []
                self._title_depth = 0
            return

        if self._current_row_id is None:
            return

        if self._title_depth > 0:
            self._title_depth += 1

        if tag == "div":
            self._current_row_depth += 1
            if "product-title" in class_tokens and self._title_depth == 0:
                self._title_depth = 1

    def handle_endtag(self, tag: str) -> None:
        if self._current_row_id is None:
            return

        if self._title_depth > 0:
            self._title_depth -= 1

        if tag != "div":
            return

        self._current_row_depth -= 1
        if self._current_row_depth > 0:
            return

        title = _clean_text(" ".join(self._current_title_parts))
        self.rows.append((self._current_row_id, title))
        self._current_row_id = None
        self._current_row_depth = 0
        self._current_title_parts = []
        self._title_depth = 0

    def handle_data(self, data: str) -> None:
        if self._title_depth > 0 and data:
            self._current_title_parts.append(data)


class Z2ULiveListingClient:
    def __init__(
        self,
        profile: Z2UProfileInfo,
        session_factory: Any | None = None,
    ) -> None:
        self.profile = profile
        self.username = str(profile.username).strip()
        self._session_factory = session_factory or (lambda profile_info: Z2USession(profile_info))
        self._session: Z2USession | None = None

    async def __aenter__(self) -> "Z2ULiveListingClient":
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def start(self) -> None:
        if self._session is not None:
            return
        session = self._session_factory(self.profile)
        await session.open()
        self._session = session

    async def close(self) -> None:
        session = self._session
        if session is not None:
            try:
                await session.close()
            except Exception as exc:
                logger.warning("Could not close Z2U live-listing client for username=%s: %s", self.username, exc)
        self._session = None

    async def get_live_listings_page(
        self,
        target: Z2UManageListTarget,
        page_number: int = 1,
    ) -> list[Z2ULiveListing]:
        if page_number < 1:
            raise ValueError("page_number must be >= 1")

        html = await self._fetch_manage_list_html(target, page_number=page_number)
        parser = _ManageListParser()
        parser.feed(html)
        listings = [
            Z2ULiveListing(
                listing_id=listing_id,
                title=title,
                lolz_item_id=_extract_lolz_item_id_from_title(title),
                page_number=page_number,
                category_name=target.category_name,
            )
            for listing_id, title in parser.rows
            if listing_id
        ]
        return listings

    async def get_all_live_listings(self, target: Z2UManageListTarget) -> list[Z2ULiveListing]:
        all_listings: list[Z2ULiveListing] = []
        seen_listing_ids: set[str] = set()
        page_number = 1

        while True:
            page_listings = await self.get_live_listings_page(target, page_number=page_number)
            logger.info(
                "Z2U listings page %s: %s listing(s) for username=%s",
                page_number,
                len(page_listings),
                self.username,
            )
            if not page_listings:
                break

            for listing in page_listings:
                if listing.listing_id in seen_listing_ids:
                    continue
                seen_listing_ids.add(listing.listing_id)
                all_listings.append(listing)

            page_number += 1

        pages_with_listings = page_number - 1
        logger.info(
            "Z2U listings fetched: username=%s pages=%s total=%s",
            self.username,
            pages_with_listings,
            len(all_listings),
        )
        return all_listings

    async def delete_listings(
        self,
        target: Z2UManageListTarget,
        listing_ids: list[str],
    ) -> tuple[int, int, list[str]]:
        normalized_ids = [str(listing_id).strip() for listing_id in listing_ids if str(listing_id).strip()]
        if not normalized_ids:
            return 0, 0, []

        deleted_listing_ids: list[str] = []
        failed_count = 0

        for index, listing_id in enumerate(normalized_ids, start=1):
            try:
                await self._delete_listings_request(target, listing_id)
            except Exception as exc:
                failed_count += 1
                logger.warning(
                    "Z2U cleanup delete request failed: username=%s category=%s listing_id=%s item_index=%s total_items=%s error=%s",
                    self.username,
                    target.category_name,
                    listing_id,
                    index,
                    len(normalized_ids),
                    exc,
                )
            else:
                deleted_listing_ids.append(listing_id)

            if index < len(normalized_ids):
                await asyncio.sleep(DELETE_REQUEST_DELAY_SEC)

        return len(deleted_listing_ids), failed_count, deleted_listing_ids

    def _require_session(self) -> Z2USession:
        if self._session is None:
            raise RuntimeError("Z2U live-listing client is not initialized. Call start() first.")
        return self._session

    async def _fetch_manage_list_html(self, target: Z2UManageListTarget, *, page_number: int) -> str:
        session = self._require_session()
        url = self._build_manage_list_url(target, page_number=page_number)
        headers = {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
            "Referer": url,
        }
        response = await session.get(url, headers=headers, emulation=Z2U_EMULATION)
        body_text = await read_text(response)
        status_code = response_status(response)
        if status_code >= 400:
            raise RuntimeError(
                "Z2U manageList request failed: "
                f"username={self.username} status={status_code} url={url} body_preview={preview(body_text)!r}"
            )
        return body_text

    async def _delete_listings_request(self, target: Z2UManageListTarget, listing_id: str) -> None:
        session = self._require_session()
        referer = self._build_manage_list_url(target, page_number=1)
        headers = {
            "Accept": "*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
            "Origin": Z2U_BASE_URL,
            "Referer": referer,
            "X-Requested-With": "XMLHttpRequest",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        }
        data = [("list_pk[]", listing_id)]
        data.append(("list_action", "delete"))

        response = await session.post("/sell/productAction", headers=headers, form=data, emulation=Z2U_EMULATION)
        body_text = await read_text(response)
        status_code = response_status(response)
        if status_code >= 400:
            raise RuntimeError(
                "Z2U productAction delete failed: "
                f"username={self.username} status={status_code} listing_id={listing_id!r} "
                f"body_preview={preview(body_text)!r}"
            )

        body = try_json_from_text(body_text)
        if not isinstance(body, dict):
            raise RuntimeError(
                "Z2U productAction delete returned a non-JSON response: "
                f"username={self.username} listing_id={listing_id!r} body_preview={preview(body_text)!r}"
            )

        code = body.get("code")
        if code == 1 or str(code) == "1":
            return

        raise RuntimeError(
            "Unexpected Z2U productAction delete response: "
            f"username={self.username} listing_id={listing_id!r} body={body!r}"
        )

    @staticmethod
    def _build_manage_list_url(target: Z2UManageListTarget, *, page_number: int) -> str:
        query = {
            "service": str(target.service_id),
            "game": str(target.game_id),
        }
        if page_number > 1:
            query["page"] = str(page_number)
        return f"{Z2U_BASE_URL}/sell/manageList?{urlencode(query)}"


def _clean_text(value: object) -> str:
    return " ".join(str(value or "").split()).strip()


def _extract_lolz_item_id_from_title(title: str) -> str:
    match = LISTING_ID_RE.search(str(title or ""))
    if match is None:
        return ""
    return match.group(1)


INSTAGRAM_MANAGE_LIST_TARGET = Z2UManageListTarget(
    service_id=int(INSTAGRAM_LISTING_TEMPLATE.get("service_id", 5)),
    game_id=int(INSTAGRAM_LISTING_TEMPLATE["game_id"]),
    category_name="instagram",
)


__all__ = [
    "INSTAGRAM_MANAGE_LIST_TARGET",
    "Z2ULiveListing",
    "Z2ULiveListingClient",
    "Z2UManageListTarget",
]
