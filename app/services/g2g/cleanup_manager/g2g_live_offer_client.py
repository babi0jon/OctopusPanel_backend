from __future__ import annotations

import json
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from app.services.g2g.api_client import (
    DEFAULT_G2G_ACCOUNTS_CAT_ID,
    DEFAULT_G2G_PAGE_SIZE,
    build_g2g_api_url,
    build_live_offer_cache_key,
    extract_first_query_value,
)
from app.services.g2g.session_manager.profile_info import G2GProfileInfo
from app.services.g2g.session_manager.session import G2GSession
from utils.logger import get_logger


logger = get_logger(__name__)


@dataclass(slots=True)
class G2GLiveOffersContext:
    seller_id: str
    default_cat_id: str
    page_size: int


@dataclass(slots=True)
class G2GLiveOfferPagination:
    total_result: int
    page_size: int
    total_pages: int


@dataclass(slots=True)
class G2GLiveOffer:
    offer_id: str
    title: str
    description: str
    cat_id: str
    page_number: int
    cache_key: str
    raw: dict[str, Any]


def _clean_text(value: object) -> str:
    return " ".join(str(value or "").split()).strip()


def _flatten_text(value: object) -> str:
    if value is None:
        return ""

    if isinstance(value, str):
        return _clean_text(value)

    if isinstance(value, list):
        parts = [_flatten_text(part) for part in value]
        return _clean_text(" ".join(part for part in parts if part))

    if isinstance(value, dict):
        for preferred_key in ("text", "plain_text", "plainText", "value", "content", "html"):
            if preferred_key in value:
                preferred_text = _flatten_text(value.get(preferred_key))
                if preferred_text:
                    return preferred_text

        parts = [_flatten_text(part) for part in value.values()]
        return _clean_text(" ".join(part for part in parts if part))

    return _clean_text(value)


def _build_cache_key(cat_id: str, page_number: int) -> str:
    return build_live_offer_cache_key(cat_id, page_number)


def _extract_offer_id(offer_data: Mapping[str, Any]) -> str:
    direct_candidates: list[str] = []

    for key in ("offer_id", "offerId", "offer_no", "offerNo", "id"):
        value = _clean_text(offer_data.get(key, ""))
        if value:
            direct_candidates.append(value)

    for key, value in offer_data.items():
        normalized_key = str(key).lower()
        if "offer" in normalized_key and "id" in normalized_key:
            normalized_value = _clean_text(value)
            if normalized_value:
                direct_candidates.append(normalized_value)

    for candidate in direct_candidates:
        if candidate.upper().startswith("G"):
            return candidate

    return direct_candidates[0] if direct_candidates else ""


def _extract_description(offer_data: Mapping[str, Any]) -> str:
    for key in ("description", "offer_description", "offerDescription", "description_text", "desc"):
        if key in offer_data:
            description = _flatten_text(offer_data.get(key))
            if description:
                return description

    for key, value in offer_data.items():
        if "description" in str(key).lower():
            description = _flatten_text(value)
            if description:
                return description

    return ""


def _extract_title(offer_data: Mapping[str, Any]) -> str:
    for key in ("title", "offer_title", "offerTitle", "name"):
        if key in offer_data:
            title = _flatten_text(offer_data.get(key))
            if title:
                return title

    for key, value in offer_data.items():
        normalized_key = str(key).lower()
        if "title" in normalized_key or normalized_key == "name":
            title = _flatten_text(value)
            if title:
                return title

    return ""


def _extract_cat_id(offer_data: Mapping[str, Any], fallback_cat_id: str) -> str:
    for key in ("cat_id", "catId", "category_id", "categoryId"):
        value = _clean_text(offer_data.get(key, ""))
        if value:
            return value

    for key, value in offer_data.items():
        normalized_key = str(key).lower()
        if "cat" in normalized_key and "id" in normalized_key:
            normalized_value = _clean_text(value)
            if normalized_value:
                return normalized_value

        if "category" in normalized_key and "id" in normalized_key:
            normalized_value = _clean_text(value)
            if normalized_value:
                return normalized_value

    return fallback_cat_id


class G2GLiveOfferClient:
    def __init__(
        self,
        profile: G2GProfileInfo,
        session_factory: Callable[[G2GProfileInfo], G2GSession] | None = None,
    ) -> None:
        self.profile = profile
        self.profile_id = str(profile.seller_id).strip()
        self._session_factory = session_factory or (lambda profile_info: G2GSession(profile_info))
        self._g2g_session: G2GSession | None = None

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def start(self) -> None:
        if self._g2g_session is not None:
            return
        if not self.profile_id:
            raise ValueError("G2G profile_id is empty")

        session = self._session_factory(self.profile)
        await session.open()
        self._g2g_session = session
        logger.info(f"Opened cookie-backed G2G session for account {self.profile_id}.")

    async def close(self) -> None:
        session = self._g2g_session
        if session is not None:
            try:
                await session.close()
            except Exception as exc:
                logger.warning(f"Could not close G2G session for account '{self.profile_id}': {exc}")

        self._g2g_session = None

    @property
    def proxy_url(self) -> str | None:
        return self.profile.proxy_url

    def _require_session(self) -> G2GSession:
        if self._g2g_session is None:
            raise RuntimeError("G2G session is not initialized. Call start() first.")
        return self._g2g_session

    async def _request_json(
        self,
        method: str,
        url: str,
        payload: dict[str, Any] | None = None,
        allow_code_4041: bool = False,
    ) -> dict[str, Any]:
        session = self._require_session()
        normalized_method = str(method or "").strip().upper()
        request_kwargs: dict[str, Any] = {}
        if payload is not None:
            request_kwargs["json"] = payload

        if normalized_method == "GET":
            response = await session.get(url, **request_kwargs)
        elif normalized_method == "POST":
            response = await session.post(url, **request_kwargs)
        elif normalized_method == "PUT":
            response = await session.put(url, **request_kwargs)
        elif normalized_method == "DELETE":
            response = await session.delete(url, **request_kwargs)
        else:
            raise ValueError(f"Unsupported G2G request method: {method!r}")

        body_text = response.text
        try:
            response_data = response.json()
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"G2G API returned invalid JSON for {url}: {body_text[:500]}") from exc

        if not isinstance(response_data, dict):
            raise RuntimeError(f"G2G API returned a non-object payload for {url}: {response_data!r}")

        if response.status_code >= 400:
            if allow_code_4041 and response_data.get("code") == 4041:
                return response_data
            raise RuntimeError(f"G2G API request failed ({response.status_code}) for {url}: {body_text[:500]}")

        return response_data

    async def open_accounts_offers_page(self) -> G2GLiveOffersContext:
        self._require_session()
        logger.info(f"Connected to configured G2G seller {self.profile_id}.")
        return G2GLiveOffersContext(
            seller_id=self.profile_id,
            default_cat_id=DEFAULT_G2G_ACCOUNTS_CAT_ID,
            page_size=DEFAULT_G2G_PAGE_SIZE,
        )

    async def get_live_offer_pagination(
        self,
        offers_context: G2GLiveOffersContext,
    ) -> G2GLiveOfferPagination:
        count_url = build_g2g_api_url(
            f"/offer/seller/{offers_context.seller_id}/my_offer_count",
            {
                "cat_id": offers_context.default_cat_id,
                "status": "live",
                "page": 1,
                "page_size": offers_context.page_size,
                "v": "v2",
            },
        )

        payload = await self._request_json("GET", count_url)
        response_code = payload.get("code")
        if response_code != 2000:
            raise RuntimeError(f"G2G count response returned code {response_code!r}: {payload}")

        payload_data = payload.get("payload")
        if not isinstance(payload_data, dict):
            raise RuntimeError("G2G count response is missing payload object")

        total_result = payload_data.get("total_result")
        page_size = payload_data.get("page_size", offers_context.page_size)
        if total_result is None or page_size is None:
            raise RuntimeError(
                f"Count response is missing pagination values: total_result={total_result!r}, page_size={page_size!r}"
            )

        try:
            total_result_value = int(str(total_result).strip())
            page_size_value = int(str(page_size).strip())
        except (TypeError, ValueError) as exc:
            raise RuntimeError(
                f"Invalid pagination values in count response: total_result={total_result!r}, page_size={page_size!r}"
            ) from exc

        if total_result_value < 0:
            raise RuntimeError(f"Invalid total_result in count response: {total_result_value}")
        if page_size_value <= 0:
            raise RuntimeError(f"Invalid page_size in count response: {page_size_value}")

        offers_context.page_size = page_size_value
        total_pages = math.ceil(total_result_value / page_size_value) if total_result_value else 0

        return G2GLiveOfferPagination(
            total_result=total_result_value,
            page_size=page_size_value,
            total_pages=total_pages,
        )

    async def get_live_offer_page_count(self, offers_context: G2GLiveOffersContext) -> int:
        pagination = await self.get_live_offer_pagination(offers_context)
        return pagination.total_pages

    def _build_live_offer_list_url(
        self,
        offers_context: G2GLiveOffersContext,
        page_number: int,
    ) -> str:
        return build_g2g_api_url(
            f"/offer/seller/{offers_context.seller_id}/my_offers",
            {
                "cat_id": offers_context.default_cat_id,
                "status": "live",
                "page_size": offers_context.page_size,
                "page": page_number,
                "v": "v2",
            },
        )

    async def get_live_offers_page(
        self,
        offers_context: G2GLiveOffersContext,
        page_number: int,
    ) -> list[G2GLiveOffer]:
        if page_number < 1:
            raise ValueError("page_number must be >= 1")

        list_url = self._build_live_offer_list_url(offers_context, page_number)
        payload = await self._request_json("GET", list_url, allow_code_4041=True)
        response_code = payload.get("code")
        if response_code == 4041:
            return []
        if response_code != 2000:
            raise RuntimeError(f"G2G offers response returned code {response_code!r}: {payload}")

        payload_obj = payload.get("payload")
        if not isinstance(payload_obj, dict):
            raise RuntimeError("G2G offers response is missing payload object")

        rows = payload_obj.get("results")
        if not isinstance(rows, list):
            raise RuntimeError("G2G offers response is missing payload.results")

        offers: list[G2GLiveOffer] = []
        for row in rows:
            if not isinstance(row, Mapping):
                continue

            offer_id = _extract_offer_id(row)
            if not offer_id:
                continue

            cat_id = _extract_cat_id(row, fallback_cat_id=offers_context.default_cat_id)
            offers.append(
                G2GLiveOffer(
                    offer_id=offer_id,
                    title=_extract_title(row),
                    description=_extract_description(row),
                    cat_id=cat_id,
                    page_number=page_number,
                    cache_key=_build_cache_key(cat_id, page_number),
                    raw=dict(row),
                )
            )

        return offers

    async def get_all_live_offers(self, offers_context: G2GLiveOffersContext) -> list[G2GLiveOffer]:
        logger.info(
            f"G2G cleanup: fetching page 1 using configured page_size={offers_context.page_size}"
        )
        first_page_offers = await self.get_live_offers_page(offers_context, 1)
        logger.info(f"G2G cleanup: fetched page 1 with {len(first_page_offers)} offer(s)")

        pagination = await self.get_live_offer_pagination(offers_context)
        all_offers: list[G2GLiveOffer] = list(first_page_offers)

        if pagination.total_pages <= 1:
            logger.info(
                f"G2G cleanup: finished fetching live offers; accumulated={len(all_offers)} "
                f"expected_total={pagination.total_result} total_pages={pagination.total_pages}"
            )
            return all_offers

        for page_number in range(2, pagination.total_pages + 1):
            logger.info(f"G2G cleanup: fetching page {page_number}/{pagination.total_pages}")
            page_offers = await self.get_live_offers_page(offers_context, page_number)
            all_offers.extend(page_offers)
            logger.info(
                f"G2G cleanup: fetched page {page_number}/{pagination.total_pages}; "
                f"offers={len(page_offers)} accumulated={len(all_offers)}/{pagination.total_result}"
            )

        logger.info(
            f"G2G cleanup: finished fetching live offers; accumulated={len(all_offers)} "
            f"expected_total={pagination.total_result} total_pages={pagination.total_pages}"
        )
        return all_offers

    async def remove_offer_groups(
        self,
        offers_context: G2GLiveOffersContext,
        grouped_offer_ids: dict[str, list[str]],
        batch_size: int = 20,
    ) -> tuple[int, int, list[str]]:
        if batch_size < 1:
            raise ValueError("batch_size must be greater than 0")
        if batch_size > 20:
            batch_size = 20

        total_success = 0
        total_fail = 0
        deleted_offer_ids: list[str] = []

        remove_url = build_g2g_api_url(
            f"/offer/seller/{offers_context.seller_id}/bulk_update",
            {"v": "v2"},
        )

        for cache_key, offer_ids in grouped_offer_ids.items():
            if not offer_ids:
                continue

            total_batches = (len(offer_ids) + batch_size - 1) // batch_size
            page_number = extract_first_query_value(f"https://dummy.local/?{cache_key}", "page") or "?"

            for batch_index, start_index in enumerate(range(0, len(offer_ids), batch_size), start=1):
                batch_offer_ids = offer_ids[start_index:start_index + batch_size]
                payload = {
                    "offer_ids": batch_offer_ids,
                    "status": "remove",
                    "cache_key": cache_key,
                }

                try:
                    logger.info(
                        f"Delete batch {batch_index} of {total_batches}: {len(batch_offer_ids)} offers from page {page_number}."
                    )
                    response_data = await self._request_json("PUT", remove_url, payload=payload)
                    response_code = response_data.get("code")
                    if response_code != 2000:
                        raise RuntimeError(f"G2G bulk_update failed with code {response_code!r}: {response_data}")

                    response_payload = response_data.get("payload")
                    if not isinstance(response_payload, dict):
                        raise RuntimeError("G2G bulk_update response is missing payload object")

                    success_count = int(response_payload.get("success", 0))
                    fail_count = int(response_payload.get("fail", 0))
                    total_success += success_count
                    total_fail += fail_count
                    if fail_count == 0 and success_count == len(batch_offer_ids):
                        deleted_offer_ids.extend(batch_offer_ids)

                    logger.info(f"Batch finished. Deleted: {success_count}. Failed: {fail_count}.")
                except Exception as exc:
                    total_fail += len(batch_offer_ids)
                    logger.warning(
                        f"Delete batch {batch_index} of {total_batches} failed on page {page_number}: {exc}"
                    )

        return total_success, total_fail, deleted_offer_ids

    async def remove_offers(
        self,
        offers_context: G2GLiveOffersContext,
        offer_ids: list[str],
        batch_size: int = 20,
    ) -> tuple[int, int, list[str]]:
        return await self.remove_offer_groups(
            offers_context=offers_context,
            grouped_offer_ids={_build_cache_key(offers_context.default_cat_id, 1): offer_ids},
            batch_size=batch_size,
        )
