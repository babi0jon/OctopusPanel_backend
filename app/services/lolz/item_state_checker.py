import asyncio
import json
import time
from dataclasses import dataclass

from app.services.lolz.client import (
    LolzAuthorizationError,
    LolzRequestError,
    normalize_lolz_api_key,
    normalize_lolz_base_urls,
    normalize_lolz_item_id,
)


class LolzItemStateSchemaError(RuntimeError):
    """Raised when LOLZ item state payload has an unexpected schema."""


@dataclass(slots=True)
class LolzItemStateResult:
    item_id: str
    item_state: str

    @property
    def should_remove(self) -> bool:
        return self.item_state in {"paid", "sold", "deleted", "closed"}

    @property
    def should_keep(self) -> bool:
        return self.item_state in {"active", "awaiting"}


class LolzItemStateChecker:
    global_request_min_interval_sec = 0.5

    def __init__(
        self,
        api_key: str,
        base_urls: list[str] | None = None,
        timeout: float = 25.0,
        proxy: str | None = None,
    ) -> None:
        try:
            import httpx
        except ModuleNotFoundError as exc:
            raise RuntimeError("httpx is required. Install it with: pip install httpx") from exc

        normalized_key = normalize_lolz_api_key(api_key)
        self.base_urls = normalize_lolz_base_urls(base_urls)

        self.api_key = normalized_key
        self.timeout = float(timeout)
        self._client = httpx.AsyncClient(
            timeout=self.timeout,
            proxy=proxy,
            trust_env=False,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Accept": "application/json",
                "User-Agent": "OctopusRelister/1.0",
            },
        )
        self._throttle_lock = asyncio.Lock()
        self._last_request_started_at = 0.0

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.aclose()

    async def _throttle_before_request(self) -> None:
        async with self._throttle_lock:
            now = time.monotonic()
            next_allowed_at = self._last_request_started_at + self.global_request_min_interval_sec
            if next_allowed_at > now:
                await asyncio.sleep(next_allowed_at - now)
            self._last_request_started_at = time.monotonic()

    async def _request_item_payload(self, item_id: str) -> dict:
        import httpx

        last_error: LolzRequestError | None = None

        for base_url in self.base_urls:
            url = f"{base_url}/{item_id}"

            try:
                await self._throttle_before_request()
                response = await self._client.get(url)
            except httpx.HTTPError as exc:
                last_error = LolzRequestError(f"Network error for {url}: {exc}")
                continue

            if response.status_code in (401, 403):
                raise LolzAuthorizationError(f"Authorization failed ({response.status_code})")

            if response.status_code >= 400:
                last_error = LolzRequestError(f"HTTP {response.status_code} for {url}")
                continue

            try:
                payload = response.json()
            except json.JSONDecodeError as exc:
                raise LolzRequestError(f"Invalid JSON response from {url}") from exc

            if not isinstance(payload, dict):
                raise LolzItemStateSchemaError(
                    f"Item {item_id}: item details response must be an object, got {type(payload).__name__}"
                )

            return payload

        if last_error is not None:
            raise last_error
        raise LolzRequestError("LZT API request failed")

    @staticmethod
    def _extract_item_state(item_id: str, payload: dict) -> str:
        item_data = payload.get("item")
        if not isinstance(item_data, dict):
            raise LolzItemStateSchemaError(f"Item {item_id}: missing 'item' object in details response")

        item_state = str(item_data.get("item_state") or "").strip().lower()
        if not item_state:
            raise LolzItemStateSchemaError(f"Item {item_id}: missing item_state in details response")

        return item_state

    async def check_item_state(self, item_id: str | int) -> LolzItemStateResult:
        normalized_item_id = normalize_lolz_item_id(item_id)
        payload = await self._request_item_payload(normalized_item_id)
        item_state = self._extract_item_state(normalized_item_id, payload)
        return LolzItemStateResult(item_id=normalized_item_id, item_state=item_state)
