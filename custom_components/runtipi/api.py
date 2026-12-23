"""API client for a Runtipi instance."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp
from yarl import URL

from .const import (
    API_APPS_INSTALLED,
    API_APP_LIFECYCLE_UPDATE,
    API_LOGIN,
    API_USER_CONTEXT,
    API_VERIFY_TOTP,
    SESSION_COOKIE_NAME,
)


UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class RuntipiError(Exception):
    """Base error for the Runtipi integration."""


class RuntipiAuthError(RuntipiError):
    """Authentication with the Runtipi instance failed."""


class RuntipiConnectionError(RuntipiError):
    """The Runtipi instance could not be reached."""


class RuntipiApiClient:
    """Thin async wrapper around the Runtipi REST API.

    Runtipi authenticates through the ``runtipi-sid`` session cookie, so the
    client stores the cookie jar and re-logs in automatically when the session
    expires.
    """

    def __init__(
        self,
        *,
        session: aiohttp.ClientSession,
        base_url: str,
        username: str,
        password: str,
        totp_secret: str | None = None,
    ) -> None:
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._username = username
        self._password = password
        self._totp_secret = totp_secret
        self._cookies: dict[str, str] = {}
        self._lock = asyncio.Lock()

    @property
    def base_url(self) -> str:
        """Return the configured base URL."""
        return self._base_url

    def _url(self, path: str) -> URL:
        return URL(f"{self._base_url}{path}")

    def _origin_headers(self, method: str) -> dict[str, str]:
        """Return Origin/Referer headers for state-changing requests.

        Runtipi's AuthGuard rejects session-authenticated POST/PUT/PATCH/DELETE
        requests whose Origin (or Referer) does not match the request host, as
        CSRF protection. Browsers send these automatically; we must do it too.
        """
        if method.upper() not in UNSAFE_METHODS:
            return {}
        origin = str(URL(self._base_url).origin())
        return {"Origin": origin, "Referer": f"{origin}/"}

    @staticmethod
    def _extract_session_cookie(resp: aiohttp.ClientResponse) -> str | None:
        """Read the Runtipi session cookie from the Set-Cookie response headers.

        Doing this directly (instead of relying on the shared cookie jar) keeps
        working for hosts the jar might reject, such as raw IP addresses.
        """
        for raw in resp.headers.getall("Set-Cookie", []):
            parts = raw.split(";")
            name, sep, value = parts[0].partition("=")
            if sep and name.strip() == SESSION_COOKIE_NAME:
                return value.strip()
        return None

    async def _login(self) -> None:
        """Log in and store the session cookie."""
        payload: dict[str, Any] = {
            "username": self._username,
            "password": self._password,
        }
        try:
            async with self._session.post(self._url(API_LOGIN), json=payload) as resp:
                data = await self._maybe_json(resp)
                if resp.status == 401:
                    raise RuntipiAuthError("Invalid username or password")
                if resp.status >= 400:
                    raise RuntipiAuthError(data.get("message") or f"Login failed (HTTP {resp.status})")
                cookie = self._extract_session_cookie(resp)
        except aiohttp.ClientError as err:
            raise RuntipiConnectionError(f"Cannot reach Runtipi instance: {err}") from err

        totp_session = data.get("totpSessionId")
        if totp_session:
            cookie = await self._verify_totp(totp_session) or cookie

        if cookie:
            self._cookies[SESSION_COOKIE_NAME] = cookie

        # Fallback: the shared jar may hold the cookie when the header parsing
        # above did not find it (e.g. multiple Set-Cookie formats).
        if SESSION_COOKIE_NAME not in self._cookies:
            for jar_cookie in self._session.cookie_jar:
                if jar_cookie.key == SESSION_COOKIE_NAME:
                    self._cookies[SESSION_COOKIE_NAME] = jar_cookie.value
        if SESSION_COOKIE_NAME not in self._cookies:
            raise RuntipiAuthError("Login succeeded but no session cookie was returned")

    async def _verify_totp(self, totp_session_id: str) -> str | None:
        """Complete a two-factor login when TOTP is enabled on the account."""
        if not self._totp_secret:
            raise RuntipiAuthError("Two-factor authentication is enabled but no TOTP secret was provided")

        code = self._generate_totp()
        payload = {"totpCode": code, "totpSessionId": totp_session_id}
        try:
            async with self._session.post(self._url(API_VERIFY_TOTP), json=payload) as resp:
                data = await self._maybe_json(resp)
                if resp.status >= 400:
                    raise RuntipiAuthError(data.get("message") or f"TOTP verification failed (HTTP {resp.status})")
                return self._extract_session_cookie(resp)
        except aiohttp.ClientError as err:
            raise RuntipiConnectionError(f"Cannot reach Runtipi instance: {err}") from err

    def _generate_totp(self) -> str:
        """Generate the current TOTP code from the stored secret."""
        import pyotp

        try:
            return pyotp.TOTP(self._totp_secret).now()
        except Exception as err:  # noqa: BLE001 - pyotp raises bare exceptions
            raise RuntipiAuthError(f"Invalid TOTP secret: {err}") from err

    async def _ensure_session(self) -> None:
        """Ensure a valid session cookie is available, logging in if needed."""
        if self._cookies:
            return
        async with self._lock:
            if not self._cookies:
                await self._login()

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        """Perform an authenticated request, retrying once on a 401."""
        await self._ensure_session()
        headers = {**self._origin_headers(method), **kwargs.pop("headers", {})}

        for attempt in range(2):
            try:
                async with self._session.request(
                    method,
                    self._url(path),
                    cookies=self._cookies,
                    headers=headers,
                    **kwargs,
                ) as resp:
                    if resp.status == 401 and attempt == 0:
                        # Session expired: drop it and re-authenticate.
                        self._cookies = {}
                        await self._ensure_session()
                        continue
                    data = await self._maybe_json(resp)
                    if resp.status >= 400:
                        raise RuntipiError(
                            data.get("message") or f"Runtipi API error (HTTP {resp.status})"
                        )
                    return data
            except aiohttp.ClientError as err:
                raise RuntipiConnectionError(f"Cannot reach Runtipi instance: {err}") from err

        raise RuntipiAuthError("Authentication failed")

    @staticmethod
    async def _maybe_json(resp: aiohttp.ClientResponse) -> dict[str, Any]:
        """Return the JSON body or an empty dict when there is none."""
        try:
            payload = await resp.json(content_type=None)
        except (aiohttp.ContentTypeError, ValueError):
            return {}
        return payload if isinstance(payload, dict) else {}

    async def async_validate(self) -> dict[str, Any]:
        """Validate credentials by fetching the user context."""
        return await self._request("GET", API_USER_CONTEXT)

    async def async_get_user_context(self) -> dict[str, Any]:
        """Return the user context (version, local domain, flags)."""
        return await self._request("GET", API_USER_CONTEXT)

    async def async_get_installed_apps(self) -> list[dict[str, Any]]:
        """Return the raw list of installed apps."""
        data = await self._request("GET", API_APPS_INSTALLED)
        return data.get("installed", [])

    async def async_update_app(self, urn: str) -> None:
        """Trigger an update for a single app."""
        await self._request(
            "PATCH",
            API_APP_LIFECYCLE_UPDATE.format(urn=urn),
            json={"performBackup": False},
        )

    async def async_update_all_apps(self) -> None:
        """Trigger an update for every app that has one available."""
        for app in await self.async_get_installed_apps():
            info = app.get("info") or {}
            metadata = app.get("metadata") or {}
            installed = int((app.get("app") or {}).get("version") or 0)
            latest = int(metadata.get("latestVersion") or 0)
            if latest > installed and info.get("urn"):
                await self.async_update_app(info["urn"])