import json
import time
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from utils.logger import get_logger


logger = get_logger(__name__)

DEFAULT_LOLZ_BASE_URLS = ("https://prod-api.lzt.market",)

QueryParams = dict[str, Any]


class LolzMarketClientProtocol(Protocol):
    """Structural interface that any LOLZ market client must implement."""

    def get_market_page(self, path: str, params: QueryParams | None, page: int) -> dict[str, Any]: ...
    def get_item(
        self,
        item_id: str | int,
        currency: str | None = None,
        extra_params: QueryParams | None = None,
    ) -> dict[str, Any]: ...


class LoggerProtocol(Protocol):
    """Minimal logger interface used by LOLZ scrapers."""

    def info(self, msg: object, *args: object) -> None: ...
    def warning(self, msg: object, *args: object) -> None: ...


class LolzClientError(RuntimeError):
    """Base error for Lolz API client failures."""


class LolzAuthorizationError(LolzClientError):
    """Raised when API token is missing or unauthorized."""


class LolzRequestError(LolzClientError):
    """Raised for network/HTTP/decoding failures during API requests."""


class LolzConfigurationError(LolzClientError, ValueError):
    """Raised for invalid client configuration values."""


class LolzMissingApiKeyError(LolzConfigurationError):
    """Raised when LOLZ API token is missing."""


class LolzInvalidPathError(LolzConfigurationError):
    """Raised when request path is malformed."""


class LolzInvalidItemIdError(LolzConfigurationError):
    """Raised when item id is missing or invalid."""


def normalize_lolz_api_key(api_key: str) -> str:
    normalized_key = str(api_key).strip()
    if not normalized_key:
        raise LolzMissingApiKeyError("LOLZ API token is required")
    return normalized_key


def normalize_lolz_base_urls(base_urls: list[str] | None) -> list[str]:
    resolved_base_urls = base_urls or list(DEFAULT_LOLZ_BASE_URLS)
    normalized_base_urls = [str(url).strip().rstrip("/") for url in resolved_base_urls if str(url).strip()]
    if not normalized_base_urls:
        raise LolzConfigurationError("At least one LOLZ API base URL is required")
    return normalized_base_urls


def normalize_lolz_item_id(item_id: str | int) -> str:
    normalized_item_id = str(item_id).strip()
    if not normalized_item_id:
        raise LolzInvalidItemIdError("LOLZ item id is required")
    if not normalized_item_id.isdigit():
        raise LolzInvalidItemIdError(f"LOLZ item id must be numeric: {item_id!r}")
    return normalized_item_id


class LolzClient:
    global_request_min_interval_sec = 0.5
    category_search_min_interval_sec = 3.0

    def __init__(
        self,
        api_key: str,
        base_urls: list[str] | None = None,
        timeout: int = 25,
    ) -> None:
        normalized_key = normalize_lolz_api_key(api_key)

        self.base_urls = normalize_lolz_base_urls(base_urls)

        self.api_key = normalized_key
        self.timeout = timeout
        self._last_any_request_at = 0.0
        self._last_search_request_at = 0.0
        logger.info(
            "Initialized LOLZ client: base_urls=%s timeout=%s",
            self.base_urls,
            self.timeout,
        )

    @staticmethod
    def _build_url(base_url: str, path: str, params: QueryParams | None) -> str:
        query = ""
        if params:
            query = "?" + urlencode(params, doseq=True)
        return f"{base_url}{path}{query}"

    @staticmethod
    def _copy_query_params(params: QueryParams | None) -> QueryParams:
        if params is None:
            return {}
        return dict(params)

    @staticmethod
    def _append_query_param(params: QueryParams, key: str, value: Any) -> QueryParams:
        params[key] = value
        return params

    @staticmethod
    def _build_headers() -> dict[str, str]:
        return {
            "Accept": "application/json",
            "User-Agent": "OctopusRelister/1.0",
        }

    def _throttle_before_request(self, is_category_search: bool) -> None:
        now = time.monotonic()
        next_allowed_at = self._last_any_request_at + self.global_request_min_interval_sec

        if is_category_search:
            search_allowed_at = (
                self._last_search_request_at + self.category_search_min_interval_sec
            )
            next_allowed_at = max(next_allowed_at, search_allowed_at)

        if next_allowed_at > now:
            time.sleep(next_allowed_at - now)

        request_started_at = time.monotonic()
        self._last_any_request_at = request_started_at
        if is_category_search:
            self._last_search_request_at = request_started_at

    def _request_text(
        self,
        path: str,
        params: QueryParams | None = None,
        *,
        is_category_search: bool = False,
    ) -> str:
        if not path.startswith("/"):
            raise LolzInvalidPathError(f"LOLZ path must start with '/': {path!r}")

        last_error: LolzRequestError | None = None
        for base_url in self.base_urls:
            url = self._build_url(base_url=base_url, path=path, params=params)
            request_headers = self._build_headers()
            request_headers["Authorization"] = f"Bearer {self.api_key}"
            logger.info(
                "LOLZ request: url=%s path=%s params=%s is_category_search=%s",
                url,
                path,
                params,
                is_category_search,
            )

            req = Request(
                url,
                headers=request_headers,
                method="GET",
            )

            try:
                self._throttle_before_request(is_category_search=is_category_search)
                with urlopen(req, timeout=self.timeout) as response:
                    payload = response.read().decode("utf-8")
                    status_code = response.status if hasattr(response, "status") else response.getcode()
                    logger.info(
                        "LOLZ response received: url=%s status=%s body_length=%s",
                        url,
                        status_code,
                        len(payload),
                    )
                    return payload
            except HTTPError as exc:
                code = exc.code
                if code in (401, 403):
                    body = exc.read().decode("utf-8", errors="ignore")
                    logger.warning(
                        "LOLZ authorization failed: url=%s status=%s body_length=%s",
                        url,
                        code,
                        len(body),
                    )
                    raise LolzAuthorizationError(f"Authorization failed ({code})") from exc

                body = exc.read().decode("utf-8", errors="ignore")
                logger.warning(
                    "LOLZ HTTP error: url=%s status=%s body_length=%s",
                    url,
                    code,
                    len(body),
                )
                last_error = LolzRequestError(f"HTTP {code} for {url}")
            except URLError as exc:
                logger.warning(
                    "LOLZ network error: url=%s error=%s",
                    url,
                    exc,
                )
                last_error = LolzRequestError(f"Network error for {url}: {exc}")

        if last_error:
            raise last_error
        raise LolzRequestError("LZT API request failed")

    def _request(
        self,
        path: str,
        params: QueryParams | None = None,
        *,
        is_category_search: bool = False,
    ) -> dict[str, Any]:
        payload = self._request_text(
            path,
            params,
            is_category_search=is_category_search,
        )
        try:
            return json.loads(payload)
        except json.JSONDecodeError as exc:
            raise LolzRequestError(f"Invalid JSON response from {path}") from exc

    def get_market_page(self, path: str, params: QueryParams | None, page: int) -> dict[str, Any]:
        page_params = self._copy_query_params(params)
        self._append_query_param(page_params, "page", page)
        normalized_path = str(path).strip()
        if not normalized_path.startswith("/"):
            raise LolzInvalidPathError(f"LOLZ market path must start with '/': {path!r}")
        return self._request(normalized_path, page_params, is_category_search=True)

    def get_item(
        self,
        item_id: str | int,
        currency: str | None = None,
        extra_params: QueryParams | None = None,
    ) -> dict[str, Any]:
        normalized_item_id = normalize_lolz_item_id(item_id)

        params: QueryParams | None = None
        if extra_params is not None:
            params = self._copy_query_params(extra_params)
        if currency is not None:
            normalized_currency = str(currency).strip().lower()
            if not normalized_currency:
                raise LolzConfigurationError("Currency value cannot be blank")
            if params is None:
                params = {}
            self._append_query_param(params, "currency", normalized_currency)

        return self._request(f"/{normalized_item_id}", params=params, is_category_search=False)

    def get_item_image(self, item_id: str | int, *, image_type: str) -> dict[str, Any]:
        return self._request(
            f"/{item_id}/image",
            params={"type": image_type},
            is_category_search=False,
        )
