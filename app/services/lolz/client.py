import json
import time
from threading import Lock
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from utils.logger import get_logger


logger = get_logger(__name__)

DEFAULT_LOLZ_BASE_URLS = ("https://prod-api.lzt.market",)
DEFAULT_LOLZ_REQUEST_HEADERS = {
    "Accept": "application/json",
    "User-Agent": "OctopusRelister/1.0",
}
LOLZ_GLOBAL_REQUEST_MIN_INTERVAL_SEC = 0.5
LOLZ_CATEGORY_SEARCH_MIN_INTERVAL_SEC = 3.0

QueryParams = dict[str, Any]


class _LolzModuleRateLimiter:
    def __init__(
        self,
        *,
        global_request_min_interval_sec: float,
        category_search_min_interval_sec: float,
    ) -> None:
        self.global_request_min_interval_sec = global_request_min_interval_sec
        self.category_search_min_interval_sec = category_search_min_interval_sec
        self._lock = Lock()
        self._next_any_request_at = 0.0
        self._next_search_request_at = 0.0

    def _seconds_until_any_request_locked(self, now: float) -> float:
        return max(0.0, self._next_any_request_at - now)

    def _seconds_until_search_request_locked(self, now: float) -> float:
        return max(0.0, max(self._next_any_request_at, self._next_search_request_at) - now)

    def seconds_until_any_request(self) -> float:
        with self._lock:
            return self._seconds_until_any_request_locked(time.monotonic())

    def seconds_until_search_request(self) -> float:
        with self._lock:
            return self._seconds_until_search_request_locked(time.monotonic())

    def reserve_delay(self, *, is_category_search: bool) -> float:
        with self._lock:
            now = time.monotonic()
            request_started_at = max(now, self._next_any_request_at)
            if is_category_search:
                request_started_at = max(request_started_at, self._next_search_request_at)

            self._next_any_request_at = (
                request_started_at + self.global_request_min_interval_sec
            )
            if is_category_search:
                self._next_search_request_at = (
                    request_started_at + self.category_search_min_interval_sec
                )

            return max(0.0, request_started_at - now)


_LOLZ_MODULE_RATE_LIMITER = _LolzModuleRateLimiter(
    global_request_min_interval_sec=LOLZ_GLOBAL_REQUEST_MIN_INTERVAL_SEC,
    category_search_min_interval_sec=LOLZ_CATEGORY_SEARCH_MIN_INTERVAL_SEC,
)


class LolzClientError(RuntimeError):
    """Base error for Lolz API client failures."""


class LolzAuthorizationError(LolzClientError):
    """Raised when API token is missing or unauthorized."""


class LolzMissingLotError(LolzClientError):
    """Raised when a LOLZ lot no longer exists."""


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
    global_request_min_interval_sec = LOLZ_GLOBAL_REQUEST_MIN_INTERVAL_SEC
    category_search_min_interval_sec = LOLZ_CATEGORY_SEARCH_MIN_INTERVAL_SEC

    def __init__(
        self,
        api_key: str,
        base_urls: list[str] | None = None,
        timeout: float = 25.0,
    ) -> None:
        normalized_key = normalize_lolz_api_key(api_key)

        self.base_urls = normalize_lolz_base_urls(base_urls)

        self.api_key = normalized_key
        self.timeout = timeout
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

    def _build_headers(self) -> dict[str, str]:
        headers = dict(DEFAULT_LOLZ_REQUEST_HEADERS)
        headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    @staticmethod
    def _is_item_details_path(path: str) -> bool:
        normalized_path = str(path).strip()
        return normalized_path.startswith("/") and normalized_path[1:].isdigit()

    def seconds_until_any_request(self) -> float:
        return _LOLZ_MODULE_RATE_LIMITER.seconds_until_any_request()

    def seconds_until_search_request(self) -> float:
        return _LOLZ_MODULE_RATE_LIMITER.seconds_until_search_request()

    def _throttle_before_request(self, is_category_search: bool) -> None:
        delay = _LOLZ_MODULE_RATE_LIMITER.reserve_delay(
            is_category_search=is_category_search,
        )
        if delay > 0.0:
            time.sleep(delay)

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
                body = exc.read().decode("utf-8", errors="ignore")
                if code == 401:
                    logger.warning(
                        "LOLZ authorization failed: url=%s status=%s body_length=%s",
                        url,
                        code,
                        len(body),
                    )
                    raise LolzAuthorizationError(f"Authorization failed ({code})") from exc
                if code == 403 and self._is_item_details_path(path):
                    logger.info(
                        "LOLZ lot not found: url=%s item_id=%s status=%s body_length=%s",
                        url,
                        path[1:],
                        code,
                        len(body),
                    )
                    raise LolzMissingLotError(f"LOLZ lot not found: {path[1:]}") from exc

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
