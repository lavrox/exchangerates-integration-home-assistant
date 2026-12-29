"""Shared fixtures. Every network call is mocked; no test touches the real API."""

from __future__ import annotations

import pytest
from homeassistant.const import CONF_API_KEY, CONF_BASE
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.exchangerates_dev.const import (
    API_BASE_URL,
    CONF_QUOTES,
    CONF_RATE_TYPE,
    CONF_UPDATE_INTERVAL,
    DOMAIN,
)

# A fake key. It is not a real key and never was.
TEST_KEY = "test-key-not-real"

# The shape of a real /v1/rates/assets reply (checked against the live API on 23 Dec 2026):
# EVERY code carries `historical_available_to`; retired ones are marked by `status`.
ASSETS = {
    "success": True,
    "data": {
        "DEM": {
            "code": "DEM",
            "name": "Deutsche Mark",
            "historical_available_from": "1980-01-02",
            "historical_available_to": "2001-12-28",
            "type": "fiat",
            "status": "retired",
        },
        "EUR": {
            "code": "EUR",
            "name": "Euro",
            "name_plural": "Euro",
            "symbol": "EUR",
            "symbol_native": "EUR",
            "decimal_digits": 2,
            "historical_available_from": "1999-01-04",
            "historical_available_to": "2026-12-22",
            "type": "fiat",
            "status": "active",
        },
        "GBP": {
            "code": "GBP",
            "name": "Pound Sterling",
            "historical_available_from": "1980-01-02",
            "historical_available_to": "2026-12-22",
            "type": "fiat",
            "status": "active",
        },
        "JPY": {
            "code": "JPY",
            "name": "Yen",
            "historical_available_from": "1980-01-02",
            "historical_available_to": "2026-12-22",
            "type": "fiat",
            "status": "active",
        },
        "USD": {
            "code": "USD",
            "name": "US Dollar",
            "historical_available_from": "1980-01-02",
            "historical_available_to": "2026-12-22",
            "type": "fiat",
            "status": "active",
        },
        "FOK": {
            "code": "FOK",
            "canonical_code": "DKK",
            "name": "Faroese Krona",
            "historical_available_from": "1980-01-02",
            "historical_available_to": "2026-12-22",
            "type": "fiat",
            "status": "active",
        },
    },
}
LATEST = {
    "success": True,
    "data": {
        "base": "USD",
        "as_of": "2026-12-23T00:00:00Z",
        "rates": {"EUR": 0.9355, "GBP": 0.78211, "JPY": 161.68, "USD": 1.0},
        "fallback_dates": {"EUR": "2026-12-22"},
    },
}
LIVE = {
    "success": True,
    "data": {
        "base": "USD",
        "as_of": "2026-12-23T08:51:31Z",
        "freshness": "current",
        "rates": {"EUR": 0.9360, "GBP": 0.78300},  # no JPY: live covers fewer currencies
    },
}
BAD_KEY = {"success": False, "error": {"code": "invalid_api_key", "message": "Invalid API key"}}


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load custom_components/ in the repo."""


@pytest.fixture
def mock_api(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """The API, answering for a good key."""
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/assets", json=ASSETS)
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/latest/USD", json=LATEST)
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/live/USD", json=LIVE)
    return aioclient_mock


@pytest.fixture
def entry() -> MockConfigEntry:
    """A set-up for USD with three quotes."""
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id="USD",
        title="exchangerates.dev USD",
        data={CONF_API_KEY: TEST_KEY, CONF_BASE: "USD"},
        options={
            CONF_QUOTES: ["EUR", "GBP", "JPY"],
            CONF_RATE_TYPE: "daily",
            CONF_UPDATE_INTERVAL: 60,
        },
    )
