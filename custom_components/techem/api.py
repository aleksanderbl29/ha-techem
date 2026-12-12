"""Async client for the Techem resident REST API (v2)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
import time
from typing import Any

import aiohttp

from .models import ConsumptionQuery, ConsumptionReport, Meter, Tenancy

API_URLS = {
    "dk": "https://techemadmin.dk/api/v2/",
    "no": "https://techemadmin.no/api/v2/",
}
# The API gateway rejects generic HTTP library user agents.
USER_AGENT = "HomeAssistant-Techem/2.0"
CLIENT_NAME = "tenant-app"
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
# Renew access tokens slightly before Techem expires them.
EXPIRY_MARGIN = 30
PAGE_LIMIT = 1000

Params = Mapping[str, str] | Sequence[tuple[str, str]]


class TechemError(Exception):
    """Base error of the Techem client."""


class TechemConnectionError(TechemError):
    """Techem could not be reached."""


class TechemApiError(TechemError):
    """Techem answered with an error."""

    def __init__(self, status: int, code: str) -> None:
        super().__init__(f"Techem returned HTTP {status} ({code})")
        self.status = status
        self.code = code


class TechemAuthError(TechemApiError):
    """Techem rejected the credentials or tokens."""


@dataclass(frozen=True)
class Tokens:
    """An access token with its expiry and the refresh token issued with it."""

    access_token: str
    access_expires_at: float
    refresh_token: str

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Tokens:
        return cls(
            access_token=data["access_token"],
            access_expires_at=time.monotonic() + data["expires_in"] - EXPIRY_MARGIN,
            refresh_token=data["refresh_token"],
        )

    @property
    def access_valid(self) -> bool:
        return time.monotonic() < self.access_expires_at


class TechemClient:
    """HTTP transport for one Techem country site."""

    def __init__(self, session: aiohttp.ClientSession, country: str) -> None:
        self._session = session
        self.base_url = API_URLS[country]

    async def request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        params: Params | None = None,
        json: Mapping[str, Any] | None = None,
    ) -> Any:
        """Send a request and return the decoded JSON body."""
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            async with self._session.request(
                method,
                self.base_url + path,
                params=params,
                json=json,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
                allow_redirects=False,
            ) as response:
                if response.ok:
                    return await response.json(content_type=None)
                code = await _problem_code(response)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise TechemConnectionError(f"Techem request failed: {err}") from err
        error = TechemAuthError if response.status == 401 else TechemApiError
        raise error(response.status, code)

    async def sign_in(self, email: str, password: str) -> Tokens:
        data = await self.request(
            "POST",
            "auth/token",
            json={"email": email, "password": password, "client": CLIENT_NAME},
        )
        return Tokens.from_api(data)

    async def refresh(self, refresh_token: str) -> Tokens:
        data = await self.request("POST", "auth/refresh", json={"refresh_token": refresh_token})
        return Tokens.from_api(data)


class TechemAuth:
    """Provides valid access tokens, rotating the refresh token exactly once.

    Techem revokes every session of a user when a refresh token is reused, so
    renewals are serialized and each new refresh token is handed to
    ``on_refresh_token`` for persistence before it is used again.
    """

    def __init__(
        self,
        client: TechemClient,
        *,
        refresh_token: str | None = None,
        credentials: tuple[str, str] | None = None,
        on_refresh_token: Callable[[str], None] | None = None,
        tokens: Tokens | None = None,
    ) -> None:
        self._client = client
        self._refresh_token = tokens.refresh_token if tokens else refresh_token
        self._credentials = credentials
        self._on_refresh_token = on_refresh_token
        self._tokens = tokens
        self._lock = asyncio.Lock()

    async def access_token(self) -> str:
        async with self._lock:
            if self._tokens is None or not self._tokens.access_valid:
                self._store(await self._renew())
            return self._tokens.access_token

    def invalidate(self) -> None:
        """Forget the access token, e.g. after Techem rejected it."""
        self._tokens = None

    async def _renew(self) -> Tokens:
        if self._refresh_token:
            try:
                return await self._client.refresh(self._refresh_token)
            except TechemAuthError:
                self._refresh_token = None
                if not self._credentials:
                    raise
        if not self._credentials:
            raise TechemAuthError(401, "no-credentials")
        return await self._client.sign_in(*self._credentials)

    def _store(self, tokens: Tokens) -> None:
        self._tokens = tokens
        self._refresh_token = tokens.refresh_token
        if self._on_refresh_token:
            self._on_refresh_token(tokens.refresh_token)


class TechemApi:
    """Authenticated access to a resident's tenancies, meters and consumption."""

    def __init__(self, client: TechemClient, auth: TechemAuth) -> None:
        self._client = client
        self._auth = auth

    async def tenancies(self) -> list[Tenancy]:
        return [Tenancy.from_api(item) for item in await self._get_all("tenancies", {"user": "me"})]

    async def meters(self, tenancy_id: int) -> list[Meter]:
        items = await self._get_all(
            "meters", {"tenancy": str(tenancy_id), "limit": str(PAGE_LIMIT)}
        )
        return [Meter.from_api(item) for item in items]

    async def consumption(self, query: ConsumptionQuery) -> ConsumptionReport:
        data = await self._get("consumption", query.to_params())
        try:
            return ConsumptionReport.from_api(data, query.quantity)
        except (KeyError, IndexError, TypeError, ValueError) as err:
            raise TechemApiError(200, "unexpected-response") from err

    async def _get(self, path: str, params: Params | None = None) -> Any:
        """GET with a valid token, retrying once if Techem rejects the token."""
        for attempt in range(2):
            try:
                return await self._client.request(
                    "GET", path, token=await self._auth.access_token(), params=params
                )
            except TechemAuthError as err:
                if attempt or err.code == "no-credentials":
                    raise
                self._auth.invalidate()
        raise AssertionError("unreachable")

    async def _get_all(self, path: str, params: Params) -> list[Mapping[str, Any]]:
        """Collect every page of a paginated list endpoint."""
        items: list[Mapping[str, Any]] = []
        next_path: str | None = path
        while next_path:
            page = await self._get(next_path, params)
            items.extend(page["results"])
            next_url = page.get("next")
            if not next_url:
                break
            if not next_url.startswith(self._client.base_url):
                raise TechemApiError(200, "unexpected-pagination")
            next_path, params = next_url.removeprefix(self._client.base_url), None
        return items


async def _problem_code(response: aiohttp.ClientResponse) -> str:
    """Return the machine readable code of a Techem problem document."""
    try:
        code = (await response.json(content_type=None)).get("code")
    except (aiohttp.ClientError, ValueError, AttributeError):
        code = None
    return (
        code
        if isinstance(code, str) and code.isascii() and len(code) <= 60
        else f"http-{response.status}"
    )
