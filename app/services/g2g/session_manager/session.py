from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any, Mapping

import httpx
from utils.cookie_helper import normalize_g2g_cookie_file_key, read_cookie_entries, write_cookie_entries
from utils.logger import get_logger

from .auth_state import G2GAuthSnapshot, get_g2g_auth_state
from .profile_info import G2GProfileInfo


G2G_BASE_URL = "https://sls.g2g.com"
TOKEN_REFRESH_PATH = "/user/refresh_access"
ACCESS_TOKEN_REFRESH_SKEW_SEC = 30.0
DEFAULT_TIMEOUT_SEC = 30.0
DEFAULT_HEADERS = {
    "accept": "application/json, text/plain, */*",
    "accept-encoding": "gzip, deflate, br, zstd",
    "cache-control": "no-cache",
    "content-type": "application/json",
    "origin": "https://www.g2g.com",
    "pragma": "no-cache",
    "priority": "u=1, i",
    "referer": "https://www.g2g.com/",
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-site",
}
logger = get_logger(__name__)


class G2GCookieError(RuntimeError):
    pass


class G2GSession:
    def __init__(
        self,
        profile: G2GProfileInfo | str,
        *,
        cookie_path: str | Path | None = None,
        base_url: str = G2G_BASE_URL,
        timeout_sec: float = DEFAULT_TIMEOUT_SEC,
        http_client: httpx.AsyncClient | None = None,
        proxy: str | None = None,
    ) -> None:
        if isinstance(profile, G2GProfileInfo):
            self.profile = profile
        else:
            self.profile = G2GProfileInfo(seller_id=str(profile or "").strip())

        self.profile_name = normalize_g2g_cookie_file_key(self.profile.seller_id)
        self.state = get_g2g_auth_state(self.profile_name, cookie_path=cookie_path or self.profile.cookie_path)
        self.base_url = str(base_url).rstrip("/")
        self.timeout_sec = float(timeout_sec)
        self.proxy = str(proxy).strip() if proxy is not None else self.profile.proxy_url
        self._http_client = http_client
        self._owns_http_client = http_client is None
        logger.info(
            "Initialized G2G session: profile=%s cookie_path=%s proxy=%s base_url=%s timeout_sec=%s",
            self.profile_name,
            self.state.cookie_path,
            self.proxy,
            self.base_url,
            self.timeout_sec,
        )

    async def __aenter__(self) -> G2GSession:
        await self.open()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def open(self) -> None:
        self._ensure_http_client()
        await self._ensure_loaded()

    async def close(self) -> None:
        if self._owns_http_client and self._http_client is not None:
            await self._http_client.aclose()
        self._http_client = None

    async def refresh_cookies(self) -> G2GAuthSnapshot:
        await self._ensure_loaded()
        async with self.state.mutation_lock:
            await self._refresh_access_token_locked()
            snapshot = self.state.snapshot()
        self._apply_access_token_header(snapshot.access_token)
        return snapshot

    async def get(self, path: str, **kwargs: Any) -> httpx.Response:
        return await self._request("GET", path, **kwargs)

    async def post(self, path: str, **kwargs: Any) -> httpx.Response:
        return await self._request("POST", path, **kwargs)

    async def put(self, path: str, **kwargs: Any) -> httpx.Response:
        return await self._request("PUT", path, **kwargs)

    async def delete(self, path: str, **kwargs: Any) -> httpx.Response:
        return await self._request("DELETE", path, **kwargs)

    def _ensure_http_client(self) -> httpx.AsyncClient:
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(
                headers=dict(DEFAULT_HEADERS),
                timeout=self.timeout_sec,
                proxy=self.proxy,
                trust_env=False,
            )
        else:
            for header_name, header_value in DEFAULT_HEADERS.items():
                if header_name not in self._http_client.headers:
                    self._http_client.headers[header_name] = header_value
        return self._http_client

    async def _request(self, method: str, path: str, *, retry_on_auth_error: bool = True, **kwargs: Any) -> httpx.Response:
        snapshot = await self._ensure_access_token()
        self._apply_access_token_header(snapshot.access_token)
        request_url = self._build_url(path)
        logger.info(
            "G2G request: profile=%s method=%s url=%s authorization=%s retry_on_auth_error=%s kwargs=%s",
            self.profile_name,
            method,
            request_url,
            snapshot.access_token,
            retry_on_auth_error,
            kwargs,
        )
        response = await self._ensure_http_client().request(method, request_url, **kwargs)
        logger.info(
            "G2G response: profile=%s method=%s url=%s status_code=%s",
            self.profile_name,
            method,
            request_url,
            response.status_code,
        )

        if retry_on_auth_error and response.status_code == 401:
            refreshed_snapshot = await self.refresh_cookies()
            self._apply_access_token_header(refreshed_snapshot.access_token)
            return await self._request(method, path, retry_on_auth_error=False, **kwargs)

        return response

    async def _ensure_loaded(self) -> None:
        if self.state.loaded:
            return

        async with self.state.mutation_lock:
            if self.state.loaded:
                return

            cookie_entries = await asyncio.to_thread(_load_cookie_entries, self.state.cookie_path)
            cookie_map = _build_cookie_map(cookie_entries)
            refresh_token = _require_cookie_value(cookie_map, "refresh_token")
            active_device_token = _require_cookie_value(cookie_map, "active_device_token")
            long_lived_token = _require_cookie_value(cookie_map, "long_lived_token")
            user_id = _extract_user_id(refresh_token)
            logger.info(
                "Loaded G2G cookie file: profile=%s cookie_path=%s proxy=%s cookie_entries=%s cookie_map=%s",
                self.profile_name,
                self.state.cookie_path,
                self.proxy,
                cookie_entries,
                cookie_map,
            )
            logger.info(
                "Prepared G2G auth state: profile=%s user_id=%s refresh_token=%s active_device_token=%s long_lived_token=%s",
                self.profile_name,
                user_id,
                refresh_token,
                active_device_token,
                long_lived_token,
            )
            self.state.load_cookie_entries(
                cookie_entries=cookie_entries,
                user_id=user_id,
                refresh_token=refresh_token,
                active_device_token=active_device_token,
                long_lived_token=long_lived_token,
            )

    async def _ensure_access_token(self) -> G2GAuthSnapshot:
        await self._ensure_loaded()
        snapshot = self.state.snapshot()
        if snapshot.is_access_token_valid(
            now=time.time(),
            min_valid_for_sec=ACCESS_TOKEN_REFRESH_SKEW_SEC,
        ):
            return snapshot

        async with self.state.mutation_lock:
            snapshot = self.state.snapshot()
            if snapshot.is_access_token_valid(
                now=time.time(),
                min_valid_for_sec=ACCESS_TOKEN_REFRESH_SKEW_SEC,
            ):
                return snapshot

            await self._refresh_access_token_locked()
            return self.state.snapshot()

    async def _refresh_access_token_locked(self) -> None:
        snapshot = self.state.snapshot()
        refresh_payload = {
            "user_id": snapshot.user_id,
            "refresh_token": snapshot.refresh_token,
            "active_device_token": snapshot.active_device_token,
            "long_lived_token": snapshot.long_lived_token,
        }
        logger.info(
            "Refreshing G2G access token: profile=%s url=%s payload=%s",
            self.profile_name,
            self._build_url(TOKEN_REFRESH_PATH),
            refresh_payload,
        )
        response = await self._ensure_http_client().post(
            self._build_url(TOKEN_REFRESH_PATH),
            json=refresh_payload,
        )
        response.raise_for_status()

        try:
            response_payload = response.json()
        except json.JSONDecodeError as exc:
            raise G2GCookieError("G2G refresh response returned invalid JSON") from exc

        payload = response_payload.get("payload")
        if not isinstance(payload, dict):
            raise G2GCookieError("G2G refresh response is missing payload")

        logger.info(
            "G2G refresh response payload: profile=%s response_payload=%s",
            self.profile_name,
            response_payload,
        )

        access_token = _require_payload_value(payload, "access_token")
        access_token_exp_raw = payload.get("access_token_exp")
        refresh_token = _require_payload_value(payload, "refresh_token")
        active_device_token = _require_payload_value(payload, "active_device_token")
        long_lived_token = _require_payload_value(payload, "long_lived_token")

        try:
            access_token_exp = float(str(access_token_exp_raw)) / 1000.0
        except (TypeError, ValueError) as exc:
            raise G2GCookieError("G2G refresh response contains invalid access_token_exp") from exc

        self.state.apply_refresh_result(
            access_token=access_token,
            access_token_exp=access_token_exp,
            refresh_token=refresh_token,
            active_device_token=active_device_token,
            long_lived_token=long_lived_token,
        )
        await asyncio.to_thread(
            _save_cookie_entries,
            self.state.cookie_path,
            self.state.build_cookie_entries_for_save(),
        )

    def _apply_access_token_header(self, access_token: str) -> None:
        client = self._ensure_http_client()
        if access_token:
            client.headers["authorization"] = access_token
            logger.info(
                "Applied G2G authorization header: profile=%s authorization=%s",
                self.profile_name,
                access_token,
            )
        else:
            client.headers.pop("authorization", None)

    def _build_url(self, path: str) -> str:
        text = str(path or "").strip()
        if not text:
            raise ValueError("G2G request path is empty")
        if text.startswith("http://") or text.startswith("https://"):
            return text
        if not text.startswith("/"):
            text = f"/{text}"
        return f"{self.base_url}{text}"


def _load_cookie_entries(cookie_path: Path) -> list[dict[str, Any]]:
    try:
        return read_cookie_entries(cookie_path)
    except FileNotFoundError as exc:
        raise G2GCookieError(f"G2G cookie file does not exist: {cookie_path}") from exc
    except OSError as exc:
        raise G2GCookieError(f"Failed to read G2G cookie file: {cookie_path}") from exc
    except ValueError as exc:
        raise G2GCookieError(str(exc)) from exc


def _build_cookie_map(cookie_entries: list[dict[str, Any]]) -> dict[str, str]:
    cookie_map: dict[str, str] = {}
    for entry in cookie_entries:
        name = str(entry.get("name") or "").strip()
        value = str(entry.get("value") or "")
        if name:
            cookie_map[name] = value
    return cookie_map


def _require_cookie_value(cookie_map: Mapping[str, str], cookie_name: str) -> str:
    value = str(cookie_map.get(cookie_name) or "").strip()
    if not value:
        raise G2GCookieError(f"G2G cookie file is missing '{cookie_name}'")
    return value


def _extract_user_id(refresh_token: str) -> str:
    user_id = str(refresh_token or "").split(".", 1)[0].strip()
    if not user_id:
        raise G2GCookieError("refresh_token does not contain a user_id prefix")
    return user_id


def _require_payload_value(payload: Mapping[str, Any], key: str) -> str:
    value = str(payload.get(key) or "").strip()
    if not value:
        raise G2GCookieError(f"G2G refresh response is missing '{key}'")
    return value


def _save_cookie_entries(cookie_path: Path, cookie_entries: list[dict[str, Any]]) -> None:
    try:
        write_cookie_entries(cookie_path, cookie_entries)
    except OSError as exc:
        raise G2GCookieError(f"Failed to save G2G cookie file: {cookie_path}") from exc
