import asyncio
from dataclasses import dataclass

from app.services.lolz.client import (
    LolzClient,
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
        return self.item_state in REMOVABLE_ITEM_STATES

    @property
    def should_keep(self) -> bool:
        return self.item_state in KEEPABLE_ITEM_STATES


REMOVABLE_ITEM_STATES = frozenset({"paid", "sold", "deleted", "closed"})
KEEPABLE_ITEM_STATES = frozenset({"active", "awaiting"})


class LolzItemStateChecker:
    def __init__(
        self,
        api_key: str,
        base_urls: list[str] | None = None,
        timeout: float = 25.0,
    ) -> None:
        self._client = LolzClient(
            api_key=api_key,
            base_urls=base_urls,
            timeout=float(timeout),
        )

    async def _request_item_payload(self, item_id: str) -> dict:
        payload = await asyncio.to_thread(self._client.get_item, item_id)
        if not isinstance(payload, dict):
            raise LolzItemStateSchemaError(
                f"Item {item_id}: item details response must be an object, got {type(payload).__name__}"
            )
        return payload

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
