"""Run the integration's own API client against the real exchangerates.dev API.

Usage (the key comes from the environment; it is never printed or written down):

    XR_API_KEY=... python tools/live_check.py

Makes 4 calls: currency list, daily rates, live rates, and one deliberately bad key
(errors never count as requests).
"""

import asyncio
import os
import sys
from pathlib import Path

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from custom_components.exchangerates_dev.api import (  # noqa: E402
    ExchangeRatesAuthError,
    ExchangeRatesClient,
)


async def main() -> int:
    key = os.environ["XR_API_KEY"]
    failures = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(("ok   " if ok else "FAIL ") + name + (f": {detail}" if detail else ""))
        if not ok:
            failures.append(name)

    headers = {"User-Agent": "Mozilla/5.0 (live_check)"}
    async with aiohttp.ClientSession(headers=headers) as session:
        client = ExchangeRatesClient(session, key)

        currencies = await client.get_currencies()
        check("currency list has codes", len(currencies) > 100, f"{len(currencies)} codes")
        check("EUR and USD listed", {"EUR", "USD"} <= currencies.keys())
        check("retired DEM left out", "DEM" not in currencies)

        daily = await client.get_rates("USD")
        check("daily base is USD", daily.base == "USD")
        check("daily EUR is a number", isinstance(daily.rates.get("EUR"), float))
        check("daily has many currencies", len(daily.rates) > 100, f"{len(daily.rates)} rates")
        check("daily as_of looks like a date", daily.as_of[:4].isdigit(), daily.as_of)

        live = await client.get_rates("USD", live=True)
        check("live EUR is a number", isinstance(live.rates.get("EUR"), float))
        check(
            "live covers fewer currencies than daily",
            len(live.rates) < len(daily.rates),
            f"{len(live.rates)} live, {len(daily.rates)} daily",
        )

        try:
            await ExchangeRatesClient(session, "not-a-real-key").get_currencies()
            check("bad key is refused", False, "no error")
        except ExchangeRatesAuthError:
            check("bad key is refused", True)

    return 1 if failures else 0


raise SystemExit(asyncio.run(main()))
