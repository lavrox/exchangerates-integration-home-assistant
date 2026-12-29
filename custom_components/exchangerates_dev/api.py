"""A small client for the exchangerates.dev API.

Only the three calls this integration needs: the list of currency codes, the
latest daily rates and the live rates. The API key goes in a header and is never
written to the log or to an exception message.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from aiohttp import ClientError, ClientSession

from .const import API_BASE_URL, CLIENT_TIMEOUT, PRECISION


class ExchangeRatesError(Exception):
    """Base error for the exchangerates.dev client."""


class ExchangeRatesAuthError(ExchangeRatesError):
    """The API key was refused."""


class ExchangeRatesConnectionError(ExchangeRatesError):
    """The API could not be reached, or sent something unreadable."""


class ExchangeRatesAccessError(ExchangeRatesError):
    """The key is valid but the account may not use this (HTTP 403)."""


class ExchangeRatesLimitError(ExchangeRatesError):
    """The key has used its allowance, or is calling too fast."""


@dataclass(frozen=True)
class Rates:
    """The rates for one base currency."""

    base: str
    as_of: str
    rates: dict[str, float]
    # Daily rates: the date a currency's rate really comes from, when it is not `as_of`.
    fallback_dates: dict[str, str] = field(default_factory=dict)
    # Live rates: "current" or "delayed".
    freshness: str | None = None


class ExchangeRatesClient:
    """Talk to https://api.exchangerates.dev."""

    def __init__(self, session: ClientSession, api_key: str) -> None:
        """Initialise the client."""
        self._session = session
        self._api_key = api_key

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """GET a path and return the `data` object of a successful reply."""
        try:
            async with asyncio.timeout(CLIENT_TIMEOUT):
                async with self._session.get(
                    f"{API_BASE_URL}{path}",
                    params=params,
                    headers={"X-API-Key": self._api_key, "Accept": "application/json"},
                ) as response:
                    status = response.status
                    body = await response.json(content_type=None)
        except (TimeoutError, ClientError, ValueError) as err:
            raise ExchangeRatesConnectionError(
                f"Could not read a reply from exchangerates.dev: {type(err).__name__}"
            ) from err

        error = body.get("error") if isinstance(body, dict) else None
        code = error.get("code") if isinstance(error, dict) else None
        message = error.get("message") if isinstance(error, dict) else None
        if status == 401:
            raise ExchangeRatesAuthError(message or "The API key was refused")
        if status == 403:
            raise ExchangeRatesAccessError(message or "This account may not use this")
        if status == 429:
            raise ExchangeRatesLimitError(message or "Request limit reached")
        if status != 200 or not isinstance(body, dict) or not body.get("success"):
            raise ExchangeRatesConnectionError(
                f"exchangerates.dev answered {status}" + (f" ({code}: {message})" if code else "")
            )
        data = body.get("data")
        if not isinstance(data, dict):
            raise ExchangeRatesConnectionError("exchangerates.dev sent no data")
        return data

    async def get_currencies(self) -> dict[str, str]:
        """Return code -> name for every active currency code.

        The list also holds retired codes (for example DEM). They are marked
        `"status": "retired"` and have no current rate, so they are left out.
        """
        data = await self._get("/v1/rates/assets")
        return {
            code: str(asset.get("name") or code)
            for code, asset in data.items()
            if isinstance(asset, dict) and asset.get("status", "active") == "active"
        }

    async def get_rates(self, base: str, *, live: bool = False) -> Rates:
        """Return the rates for `base`: daily rates, or live rates."""
        kind = "live" if live else "latest"
        path = f"/v1/rates/{kind}/{base}"
        try:
            # The API rounds to 6 decimal places unless told otherwise, which leaves a
            # rate such as VND to USD with two significant digits.
            data = await self._get(path, {"decimal_places": PRECISION})
        except ExchangeRatesConnectionError as err:
            if "answered 400" not in str(err):
                raise
            data = await self._get(path)  # an API that does not take the parameter
        raw = data.get("rates")
        if not isinstance(raw, dict):
            raise ExchangeRatesConnectionError("exchangerates.dev sent no rates")
        return Rates(
            base=str(data.get("base", base)),
            as_of=str(data.get("as_of", "")),
            rates={
                code: float(value) for code, value in raw.items() if isinstance(value, (int, float))
            },
            fallback_dates={
                str(code): str(day) for code, day in (data.get("fallback_dates") or {}).items()
            },
            freshness=data.get("freshness"),
        )
