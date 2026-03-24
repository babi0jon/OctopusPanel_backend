import asyncio
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from rnet import Client, Emulation  # type: ignore[import-not-found]

from utils.cookie_helper import normalize_z2u_cookie_file_key, read_cookie_entries
from utils.logger import get_logger

from .auth_state import get_z2u_auth_state
from .profile_info import Z2UProfileInfo, get_profile_info


Z2U_BASE_URL = "https://www.z2u.com"
DEFAULT_TIMEOUT = timedelta(seconds=90)
ALLOWED_COOKIE_NAMES = frozenset({"Z2U_SESSID", "cf_clearance"})
SESSION_CHECK_PATH = "/getRegion.html"
SESSION_CHECK_HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Referer": f"{Z2U_BASE_URL}/My/index",
    "X-Requested-With": "XMLHttpRequest",
}
SESSION_CHECK_BODY_PREVIEW_LIMIT = 200
Z2U_EMULATION = getattr(Emulation, "Chrome145", Emulation.Chrome142)
DEFAULT_HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}
logger = get_logger(__name__)


class Z2UCookieError(RuntimeError):
    pass


@dataclass(frozen=True)
class Z2USessionCheckResult:
    username: str
    session_alive: bool
    checked_at: datetime
    status_code: int | None = None
    error: str | None = None
    body_preview: str | None = None


class Z2USession:
    def __init__(
        self,
        profile: Z2UProfileInfo | str,
        *,
        cookie_path: str | Path | None = None,
        base_url: str = Z2U_BASE_URL,
        rnet_client: Client | None = None,
    ) -> None:
        if isinstance(profile, Z2UProfileInfo):
            self.profile = profile
        else:
            self.profile = Z2UProfileInfo(username=str(profile or "").strip())

        self.username = normalize_z2u_cookie_file_key(self.profile.username)
        self.state = get_z2u_auth_state(self.username, cookie_path=cookie_path or self.profile.cookie_path)
        self.base_url = str(base_url).rstrip("/")
        self._rnet_client = rnet_client
        self._owns_rnet_client = rnet_client is None
        self._cookie_header = ""

    async def __aenter__(self) -> "Z2USession":
        await self.open()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def open(self) -> None:
        await self._ensure_loaded()
        self._ensure_client()

    async def close(self) -> None:
        client = self._rnet_client
        if self._owns_rnet_client and client is not None:
            close_method = getattr(client, "close", None)
            if callable(close_method):
                close_result = close_method()
                if asyncio.iscoroutine(close_result):
                    await close_result
        self._rnet_client = None

    async def get(self, path: str, **kwargs: Any) -> Any:
        return await self._request("get", path, **kwargs)

    async def post(self, path: str, **kwargs: Any) -> Any:
        return await self._request("post", path, **kwargs)

    async def put(self, path: str, **kwargs: Any) -> Any:
        return await self._request("put", path, **kwargs)

    async def delete(self, path: str, **kwargs: Any) -> Any:
        return await self._request("delete", path, **kwargs)

    async def check_alive(self) -> Z2USessionCheckResult:
        checked_at = datetime.now(UTC)
        status_code: int | None = None
        error: str | None = None
        body_preview: str | None = None
        session_alive = False

        try:
            resp = await self.get(SESSION_CHECK_PATH, headers=SESSION_CHECK_HEADERS, emulation=Z2U_EMULATION)
            status_code = _response_status(resp)
            body_text = await _read_text(resp)
            session_alive = status_code < 400 and _validate_session_check_body(body_text)
            if not session_alive:
                body_preview = _preview(body_text, SESSION_CHECK_BODY_PREVIEW_LIMIT)
                error = (
                    f"Unexpected Z2U session check response: status={status_code} body_preview={body_preview!r}"
                )
        except Exception as exc:
            error = str(exc)

        self.state.mark_check_result(
            checked_at=checked_at,
            session_alive=session_alive,
            status_code=status_code,
            error=error,
            body_preview=body_preview,
        )
        return Z2USessionCheckResult(
            username=self.username,
            session_alive=session_alive,
            checked_at=checked_at,
            status_code=status_code,
            error=error,
            body_preview=body_preview,
        )

    def _ensure_client(self) -> Client:
        if self._rnet_client is None:
            self._rnet_client = Client(timeout=DEFAULT_TIMEOUT, headers=dict(DEFAULT_HEADERS), cookie_store=False)
        return self._rnet_client

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        await self._ensure_loaded()
        headers = dict(DEFAULT_HEADERS)
        raw_headers = kwargs.pop("headers", None)
        if raw_headers:
            headers.update({str(key): str(value) for key, value in raw_headers.items() if key and value is not None})
        if self._cookie_header and "Cookie" not in headers and "cookie" not in headers:
            headers["Cookie"] = self._cookie_header

        request_url = self._build_url(path)
        logger.info("Z2U request: username=%s method=%s url=%s", self.username, method.upper(), request_url)
        response = await getattr(self._ensure_client(), method)(request_url, headers=headers, **kwargs)
        logger.info("Z2U response: username=%s method=%s url=%s", self.username, method.upper(), request_url)
        return response

    async def _ensure_loaded(self) -> None:
        if self.state.loaded:
            self._cookie_header = _build_cookie_header(self.state.cookie_entries)
            return

        async with self.state.mutation_lock:
            if not self.state.loaded:
                cookie_entries = await asyncio.to_thread(_load_cookie_entries, self.state.cookie_path)
                self.state.load_cookie_entries(cookie_entries)

        self._cookie_header = _build_cookie_header(self.state.cookie_entries)

    def _build_url(self, path: str) -> str:
        text = str(path or "").strip()
        if not text:
            raise ValueError("Z2U request path is empty")
        if text.startswith("http://") or text.startswith("https://"):
            return text
        if not text.startswith("/"):
            text = f"/{text}"
        return f"{self.base_url}{text}"


def _build_cookie_header(cookie_entries: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for entry in cookie_entries:
        name = str(entry.get("name") or "").strip()
        value = entry.get("value")
        if name not in ALLOWED_COOKIE_NAMES or value is None:
            continue
        parts.append(f"{name}={value}")

    if not any(part.startswith("Z2U_SESSID=") for part in parts):
        raise Z2UCookieError("Z2U_SESSID cookie not found in cookie file")

    return "; ".join(parts)


def _load_cookie_entries(cookie_path: Path) -> list[dict[str, Any]]:
    try:
        return read_cookie_entries(cookie_path)
    except FileNotFoundError as exc:
        raise Z2UCookieError(f"Z2U cookie file does not exist: {cookie_path}") from exc
    except OSError as exc:
        raise Z2UCookieError(f"Failed to read Z2U cookie file: {cookie_path}") from exc
    except ValueError as exc:
        raise Z2UCookieError(str(exc)) from exc


def _validate_session_check_body(body: str) -> bool:
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return False
    return isinstance(payload, dict) and payload.get("code") == 1


def _response_status(resp: Any) -> int:
    try:
        return resp.status.as_int()
    except Exception:
        try:
            return int(resp.status)
        except Exception:
            return -1


async def _read_text(resp: Any) -> str:
    try:
        text = await resp.text()
        return text if isinstance(text, str) else str(text)
    except Exception as exc:
        return f"<failed to read text: {type(exc).__name__}: {exc}>"


def _preview(text: str, limit: int) -> str:
    return str(text)[:limit]


async def check_profile_session(username: str) -> Z2USessionCheckResult:
    profile = get_profile_info(username)
    async with Z2USession(profile) as session:
        return await session.check_alive()


async def assert_profile_session_alive(username: str) -> Z2USessionCheckResult:
    result = await check_profile_session(username)
    if result.session_alive:
        return result

    raise ValueError(
        f"Z2U session for username '{result.username}' is invalid or expired. Load fresh cookies."
    )
