from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qs, urlparse

from app.services.lolz.scrapers.base_scraper import BaseScraper, LolzSchemaError


STEAM_ALLOWED_FILTERS = frozenset(
    {
        "page",
        "pmin",
        "pmax",
        "title",
        "order_by",
        "tag_id[]",
        "not_tag_id[]",
        "public_tag_id[]",
        "not_public_tag_id[]",
        "origin[]",
        "not_origin[]",
        "user_id",
        "nsb",
        "sb",
        "nsb_by_me",
        "sb_by_me",
        "currency",
        "email_login_data",
        "email_type[]",
        "email_provider[]",
        "not_email_provider[]",
        "parse_same_item_ids",
        "item_domain",
        "game[]",
        "hours_played",
        "hours_played_max",
        "eg",
        "vac[]",
        "vac_skip_game_check",
        "rt",
        "trade_ban",
        "trade_limit",
        "daybreak",
        "limit",
        "mafile",
        "reg",
        "reg_period",
        "lmin",
        "lmax",
        "rmin",
        "rmax",
        "wingman_rmin",
        "wingman_rmax",
        "no_vac",
        "mm_ban",
        "balance_min",
        "balance_max",
        "inv_game",
        "inv_min",
        "inv_max",
        "friends_min",
        "friends_max",
        "gmin",
        "gmax",
        "win_count_min",
        "win_count_max",
        "medal_id[]",
        "medal_operator_or",
        "medal_min",
        "medal_max",
        "gift[]",
        "gift_min",
        "gift_max",
        "recently_hours_min",
        "recently_hours_max",
        "country[]",
        "not_country[]",
        "cs2_profile_rank_min",
        "cs2_profile_rank_max",
        "solommr_min",
        "solommr_max",
        "d2_game_count_min",
        "d2_game_count_max",
        "d2_win_count_min",
        "d2_win_count_max",
        "d2_behavior_min",
        "d2_behavior_max",
        "faceit_lvl_min",
        "faceit_lvl_max",
        "points_min",
        "points_max",
        "relevant_gmin",
        "relevant_gmax",
        "last_trans_date",
        "last_trans_date_period",
        "last_trans_date_later",
        "last_trans_date_period_later",
        "no_trans",
        "trans",
        "gifts_purchase_min",
        "gifts_purchase_max",
        "refunds_purchase_min",
        "refunds_purchase_max",
        "ingame_purchase_min",
        "ingame_purchase_max",
        "games_purchase_min",
        "games_purchase_max",
        "purchase_min",
        "purchase_max",
        "has_activated_keys",
        "elo_min",
        "elo_max",
        "cs2_map_rank",
        "cs2_map_rmin",
        "cs2_map_rmax",
        "has_faceit",
        "faceit_csgo_lvl_min",
        "faceit_csgo_lvl_max",
        "rust_deaths_min",
        "rust_deaths_max",
        "rust_kills_min",
        "rust_kills_max",
        "d2_last_match_date",
        "d2_last_match_date_period",
        "cards_min",
        "cards_max",
        "cards_games_min",
        "cards_games_max",
        "skip_vac_inv",
    }
)
STEAM_DEEP_OBJECT_FILTERS = frozenset({"hours_played", "hours_played_max"})


class SteamScraper(BaseScraper):
    search_path = "/steam"
    builder_category = "steam"
    log_label = "Steam accounts"

    @staticmethod
    def filters_from_url(url: str) -> dict[str, Any]:
        parsed = urlparse(url)
        raw = parse_qs(parsed.query, keep_blank_values=False)
        filters: dict[str, Any] = {}

        for key, values in raw.items():
            if any(key.startswith(f"{deep_key}[") for deep_key in STEAM_DEEP_OBJECT_FILTERS):
                continue
            filters[key] = values if len(values) > 1 else values[0]

        for deep_key in STEAM_DEEP_OBJECT_FILTERS:
            nested: dict[str, Any] = {}
            prefix = f"{deep_key}["
            for key, values in raw.items():
                if key.startswith(prefix) and key.endswith("]"):
                    nested[key[len(prefix) : -1]] = values[-1]
            if nested:
                filters[deep_key] = nested

        return filters

    @staticmethod
    def supported_search_values() -> list[str]:
        return sorted(STEAM_ALLOWED_FILTERS)

    @staticmethod
    def _params_from_url(url: str) -> dict[str, Any]:
        return SteamScraper.filters_from_url(url)

    def _effective_params(self, url: str) -> dict[str, Any]:
        filters = self.filters_from_url(url)
        filters["currency"] = self.target_price_currency
        return self._serialize_params(filters)

    def search(self, **filters: Any) -> dict[str, Any]:
        search_filters = dict(filters)
        page = int(search_filters.pop("page", 1))
        search_filters.setdefault("currency", self.target_price_currency)
        return self.client.get_market_page(
            path=self.search_path,
            params=self._serialize_params(search_filters),
            page=page,
        )

    def iter_search(self, **filters: Any):
        page = int(filters.pop("page", 1))
        while True:
            payload = self.search(page=page, **filters)
            items, has_next = self._validate_page_payload(payload, page)
            for item in items:
                yield item
            if not has_next:
                break
            page += 1

    def search_from_url(self, url: str) -> dict[str, Any]:
        return self.search(**self.filters_from_url(url))

    def get_account(
        self,
        item_id: int | str,
        *,
        parse_same_item_ids: bool | None = None,
        currency: str | None = None,
    ) -> dict[str, Any]:
        extra_params: dict[str, Any] = {}
        if parse_same_item_ids is not None:
            extra_params["parse_same_item_ids"] = self._stringify(parse_same_item_ids)
        return self.client.get_item(
            item_id=item_id,
            currency=currency,
            extra_params=extra_params or None,
        )

    def extract_account_info(
        self,
        item_id: int | str,
        *,
        parse_same_item_ids: bool | None = None,
        include_raw_item: bool = False,
    ) -> dict[str, Any]:
        payload = self.get_account(
            item_id,
            parse_same_item_ids=parse_same_item_ids,
            currency=self.target_price_currency,
        )
        item = payload.get("item") or {}
        if not isinstance(item, dict):
            raise LolzSchemaError(f"unexpected item payload for item_id={item_id!r}")

        info = {
            "item_id": item.get("item_id") or item_id,
            "title": item.get("title"),
            "price": item.get("price"),
            "price_currency": item.get("price_currency"),
            "item_origin": item.get("item_origin"),
            "item_domain": item.get("item_domain"),
            "email_type": item.get("email_type"),
            "email_provider": item.get("email_provider"),
            "item_link": payload.get("itemLink"),
            "same_items_ids": payload.get("sameItemsIds"),
            "same_items_count": payload.get("sameItemsCount"),
            "steam": {k: v for k, v in item.items() if k.startswith("steam_")},
        }

        if include_raw_item:
            info["raw_item"] = item
        return info

    def _serialize_params(self, params: Mapping[str, Any]) -> dict[str, Any]:
        serialized: dict[str, Any] = {}
        for raw_key, value in params.items():
            if value is None:
                continue
            key = self._normalize_filter_name(raw_key)

            if key in STEAM_DEEP_OBJECT_FILTERS:
                if not isinstance(value, Mapping):
                    raise TypeError(f"{raw_key} must be a mapping, got {type(value).__name__}")
                for inner_key, inner_value in value.items():
                    if inner_value is None:
                        continue
                    serialized[f"{key}[{inner_key}]"] = self._stringify(inner_value)
                continue

            if isinstance(value, Mapping):
                raise TypeError(
                    f"{raw_key} is not a deepObject filter; pass a scalar or list instead"
                )

            if isinstance(value, (list, tuple, set, frozenset)):
                serialized[key] = [self._stringify(item) for item in value if item is not None]
                continue

            serialized[key] = self._stringify(value)
        return serialized

    @staticmethod
    def _stringify(value: Any) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        return str(value)

    @staticmethod
    def _normalize_filter_name(name: str) -> str:
        if name in STEAM_ALLOWED_FILTERS:
            return name
        alias = f"{name}[]"
        if alias in STEAM_ALLOWED_FILTERS:
            return alias
        raise KeyError(
            f"unsupported Steam search filter: {name!r}. "
            "Use one of the official GET /steam parameters from market.json"
        )
