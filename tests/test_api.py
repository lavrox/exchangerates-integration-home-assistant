"""The client: headers, error mapping, retired codes."""

from __future__ import annotations

import aiohttp
import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.exchangerates_dev.api import (
    ExchangeRatesAccessError,
    ExchangeRatesAuthError,
    ExchangeRatesClient,
    ExchangeRatesConnectionError,
    ExchangeRatesLimitError,
)
from custom_components.exchangerates_dev.const import API_BASE_URL

from .conftest import BAD_KEY, LATEST, TEST_KEY


async def test_currencies_skip_retired_codes(hass: HomeAssistant, mock_api) -> None:
    client = ExchangeRatesClient(async_get_clientsession(hass), TEST_KEY)
    currencies = await client.get_currencies()
    assert "DEM" not in currencies  # retired
    assert currencies["EUR"] == "Euro"
    assert "FOK" in currencies  # an alias code still has rates
    assert len(currencies) == 5


async def test_key_is_sent_in_a_header_only(hass: HomeAssistant, mock_api) -> None:
    client = ExchangeRatesClient(async_get_clientsession(hass), TEST_KEY)
    await client.get_rates("USD")
    method, url, _, headers = mock_api.mock_calls[-1]
    assert headers["X-API-Key"] == TEST_KEY
    assert TEST_KEY not in str(url)
    assert str(url) == f"{API_BASE_URL}/v1/rates/latest/USD?decimal_places=12"


async def test_live_uses_the_live_path(hass: HomeAssistant, mock_api) -> None:
    client = ExchangeRatesClient(async_get_clientsession(hass), TEST_KEY)
    rates = await client.get_rates("USD", live=True)
    assert str(mock_api.mock_calls[-1][1]).endswith("/v1/rates/live/USD?decimal_places=12")
    assert rates.rates == {"EUR": 0.936, "GBP": 0.783}
    assert rates.as_of == "2026-12-23T08:51:31Z"


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, ExchangeRatesAuthError),
        (403, ExchangeRatesAccessError),
        (429, ExchangeRatesLimitError),
        (500, ExchangeRatesConnectionError),
        (404, ExchangeRatesConnectionError),
    ],
)
async def test_error_mapping(hass: HomeAssistant, aioclient_mock, status, error) -> None:
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/latest/USD", status=status, json=BAD_KEY)
    client = ExchangeRatesClient(async_get_clientsession(hass), TEST_KEY)
    with pytest.raises(error):
        await client.get_rates("USD")


async def test_error_text_never_holds_the_key(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/latest/USD", exc=aiohttp.ClientError(TEST_KEY))
    client = ExchangeRatesClient(async_get_clientsession(hass), TEST_KEY)
    with pytest.raises(ExchangeRatesConnectionError) as info:
        await client.get_rates("USD")
    assert TEST_KEY not in str(info.value)


async def test_unreadable_reply(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/latest/USD", text="<html>oops</html>")
    client = ExchangeRatesClient(async_get_clientsession(hass), TEST_KEY)
    with pytest.raises(ExchangeRatesConnectionError):
        await client.get_rates("USD")


async def test_success_false_is_an_error(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/latest/USD", json={"success": False})
    client = ExchangeRatesClient(async_get_clientsession(hass), TEST_KEY)
    with pytest.raises(ExchangeRatesConnectionError):
        await client.get_rates("USD")


async def test_403_is_not_a_bad_key(hass: HomeAssistant, aioclient_mock) -> None:
    """403 means the account lacks an entitlement; entering a new key cannot fix it."""
    aioclient_mock.get(
        f"{API_BASE_URL}/v1/rates/live/USD",
        status=403,
        json={"success": False, "error": {"code": "forbidden", "message": "Not on your plan"}},
    )
    client = ExchangeRatesClient(async_get_clientsession(hass), TEST_KEY)
    with pytest.raises(ExchangeRatesAccessError, match="Not on your plan"):
        await client.get_rates("USD", live=True)


async def test_small_rates_keep_their_digits(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(
        f"{API_BASE_URL}/v1/rates/latest/VND",
        json={
            "success": True,
            "data": {
                "base": "VND",
                "as_of": "2026-12-23T00:00:00Z",
                "rates": {"USD": 3.8290703e-05},
            },
        },
    )
    client = ExchangeRatesClient(async_get_clientsession(hass), TEST_KEY)
    rates = await client.get_rates("VND")
    assert rates.rates["USD"] == 3.8290703e-05
    assert "decimal_places=12" in str(aioclient_mock.mock_calls[-1][1])


async def test_falls_back_when_the_api_refuses_decimal_places(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(
        f"{API_BASE_URL}/v1/rates/latest/USD?decimal_places=12",
        status=400,
        json={"success": False, "error": {"code": "invalid_parameter", "message": "bad"}},
    )
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/latest/USD", json=LATEST)
    client = ExchangeRatesClient(async_get_clientsession(hass), TEST_KEY)
    rates = await client.get_rates("USD")
    assert rates.rates["EUR"] == 0.9355
    assert len(aioclient_mock.mock_calls) == 2


async def test_reads_fallback_dates_and_freshness(hass: HomeAssistant, mock_api) -> None:
    client = ExchangeRatesClient(async_get_clientsession(hass), TEST_KEY)
    daily = await client.get_rates("USD")
    assert daily.fallback_dates == {"EUR": "2026-12-22"}
    assert daily.freshness is None
    live = await client.get_rates("USD", live=True)
    assert live.freshness == "current"


async def test_unexpected_400_is_not_retried_forever(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/latest/USD", status=400, json=BAD_KEY)
    client = ExchangeRatesClient(async_get_clientsession(hass), TEST_KEY)
    with pytest.raises(ExchangeRatesConnectionError):
        await client.get_rates("USD")
    assert len(aioclient_mock.mock_calls) == 2  # once with the parameter, once without
