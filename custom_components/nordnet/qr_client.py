"""Experimental Nordnet QR client; no password or token persistence.

Protocol reference: hpasic/nordnet-mcp (MIT); see THIRD_PARTY_NOTICES.md.
Only authentication requests and portfolio GETs are implemented. The session
itself is a normal web session, not a server-enforced read-only credential.
"""
from __future__ import annotations

import asyncio
import base64
import re
import time
from urllib.parse import urlencode

import aiohttp

AUTH = "https://api.prod.nntech.io/authentication/v1/methods/luna"
SENTINEL = "NO_NTAG_RECEIVED_YET"


class NordnetError(Exception):
    """A sanitized error safe to display without leaking session material."""


class LoginExpired(NordnetError):
    """The user must approve a fresh login."""


class QRClient:
    """One client per login/account connection; caller owns the HTTP session."""

    def __init__(self, http: aiohttp.ClientSession, market: str = "dk", clock=time.monotonic):
        if market not in {"dk", "se", "no", "fi"}:
            raise ValueError("Unsupported Nordnet market")
        self.http = http
        self.market = market
        self.web = f"https://www.nordnet.{market}"
        self.api = f"https://public.nordnet.{market}/api/2"
        self._clock = clock
        self._order = None
        self._token = None
        self._ntag = SENTINEL
        self._lock = asyncio.Lock()

    async def _request(self, method, url, *, text=False, **kwargs):
        # Do not log request/response bodies, cookies, or nonce-bearing URLs.
        try:
            async with self.http.request(
                method, url, allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=20), **kwargs
            ) as response:
                if response.status == 401:
                    self.clear()
                    raise LoginExpired("Nordnet requires a new login")
                if not 200 <= response.status < 300:
                    raise NordnetError(f"Nordnet returned HTTP {response.status}")
                cookies = {key: value.value for key, value in response.cookies.items()}
                # The web service may rotate a live session cookie. Future
                # requests must use the replacement, not our previous copy.
                if self._token and url.startswith(self.web + '/') and 'NNX_SESSION_ID' in cookies:
                    replacement = cookies['NNX_SESSION_ID']
                    if not replacement:
                        self.clear()
                        raise LoginExpired("Nordnet requires a new login")
                    self._token = replacement
                if response.status == 204:
                    return None, cookies
                return (await response.text() if text else await response.json()), cookies
        except (aiohttp.ClientError, asyncio.TimeoutError):
            raise NordnetError("Could not reach Nordnet") from None
        except ValueError:
            raise NordnetError("Nordnet returned an unreadable response") from None

    async def start(self):
        async with self._lock:
            self.clear()
            data, _ = await self._request("GET", AUTH + "/start")
            self._order = {
                "signing": data["signingNonce"], "login": data["loginNonce"],
                "started": self._clock(), "captured": False,
            }
            return self.qr_url

    @property
    def qr_url(self):
        if not self._order:
            return None
        return self.web + "/login/web/app?" + urlencode({"signing_nonce": self._order["signing"]})

    def _headers(self, token=None):
        token = token or self._token
        if not token:
            raise LoginExpired("Nordnet requires a new login")
        return {
            "Accept": "application/json", "client-id": "NEXT",
            "ntag": self._ntag, "Origin": self.web, "Referer": self.web + "/",
            "Cookie": "NNX_SESSION_ID=" + token,
        }

    async def poll(self):
        async with self._lock:
            order = self._order
            if not order or self._clock() - order["started"] > 100:
                self._order = None
                raise LoginExpired("QR code expired; start again")
            data, _ = await self._request("POST", AUTH + "/poll", json={"signingNonce": order["signing"]})
            order["signing"] = data.get("signingNonce", order["signing"])
            order["login"] = data.get("loginNonce", order["login"])
            state = data.get("state")
            if state == "CAPTURED":
                if not order["captured"]:
                    order.update(captured=True, started=self._clock())
                return "captured"
            if state in {"EXPIRED", "CANCELLED", "FAILED", "REJECTED"}:
                self._order = None
                raise LoginExpired("Login expired or was declined")
            if state != "SIGNED":
                return "pending"
            try:
                await self._complete(order)
            finally:
                self._order = None
            return "signed"

    async def _complete(self, order):
        await self._request("GET", self.web + "/next-external/csrf", text=True)
        _, cookies = await self._request(
            "POST", self.web + "/nnxapi/authentication/v2/sessions", text=True,
            headers={"ntag": self._ntag},
            json={"authenticationProvider": "LUNA", "countryCode": self.market.upper(),
                  "luna": {"signingNonce": order["signing"], "loginNonce": order["login"]}},
        )
        token = cookies.get("NNX_SESSION_ID")
        if not token:
            raise NordnetError("Approval did not create a session")
        headers = self._headers(token)
        await self._request("POST", self.web + "/api/2/authentication/nnx-session/login", headers=headers, json={}, text=True)
        # Same page metadata that the website uses for its ntag header.
        page, _ = await self._request("GET", self.web + "/", headers=headers, text=True)
        match = re.search(r'\\"ntag\\":\\"([0-9a-fA-F-]+)\\"', page)
        if match:
            self._ntag = match.group(1)
        verified, _ = await self._request("GET", self.web + "/nnxapi/authentication/v2/sessions/verify", headers=self._headers(token))
        if verified.get("hasOnpremSession") is not True:
            raise LoginExpired("Approved login did not establish a portfolio session")
        self._token = token

    async def _get(self, path):
        headers = self._headers()
        # Cookie belongs to the www host; API uses the documented session
        # Basic header and must never receive the www cookie explicitly.
        headers.pop("Cookie")
        credentials = base64.b64encode(f"{self._token}:{self._token}".encode()).decode()
        headers["Authorization"] = "Basic " + credentials
        try:
            data, _ = await self._request("GET", self.api + path, headers=headers)
            return data
        except LoginExpired:
            self.clear()
            raise

    async def accounts(self):
        return await self._get("/accounts")

    async def account_info(self, account_id: int):
        return await self._get(f"/accounts/{int(account_id)}/info")

    async def positions(self, account_id: int):
        return await self._get(f"/accounts/{int(account_id)}/positions")

    async def transactions_today(self, account_id: int):
        data = await self._get(f"/accounts/{int(account_id)}/returns/transactions/today?include_credit_account=false")
        return [] if data is None else data

    async def verify(self):
        data, _ = await self._request("GET", self.web + "/nnxapi/authentication/v2/sessions/verify", headers=self._headers())
        if not isinstance(data, dict) or not isinstance(data.get("hasOnpremSession"), bool):
            raise NordnetError("Unexpected Nordnet session verification response")
        if data.get("hasOnpremSession") is not True:
            self.clear()
            raise LoginExpired("Nordnet requires a new login")

    async def refresh_authorization(self):
        """Use the website's normal renewal request for an approved session.

        This cannot restore an expired/revoked login. The returned authorization
        body is neither exposed as sensor data nor persisted.
        """
        await self._request('POST', self.web + '/nnxapi/authorization/v1/tokens',
                            headers=self._headers(), json={}, text=True)

    def clear(self):
        self._order = self._token = None
        self._ntag = SENTINEL
        if self.http is not None:
            self.http.cookie_jar.clear()
