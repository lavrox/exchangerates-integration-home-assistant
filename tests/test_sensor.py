"""Set-up, sensor values, failures and refresh."""

from __future__ import annotations

from datetime import timedelta

import aiohttp
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.exchangerates_dev.const import (
    API_BASE_URL,
    CONF_RATE_TYPE,
)

from .conftest import ASSETS, BAD_KEY, LATEST, TEST_KEY


async def test_sensors_show_the_rates(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    eur = hass.states.get("sensor.exchangerates_dev_usd_eur")
    assert eur is not None
    assert float(eur.state) == 0.9355
    assert eur.attributes["unit_of_measurement"] == "EUR"
    assert eur.attributes["base_currency"] == "USD"
    assert eur.attributes["as_of"] == "2026-12-23T00:00:00Z"
    assert eur.attributes["rate_type"] == "daily"
    assert eur.attributes["attribution"] == "Rates from exchangerates.dev"
    assert float(hass.states.get("sensor.exchangerates_dev_usd_jpy").state) == 161.68
    # Only the chosen currencies get a sensor.
    assert hass.states.get("sensor.exchangerates_dev_usd_usd") is None


async def test_one_request_per_refresh_whatever_the_number_of_sensors(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    rate_calls = [c for c in mock_api.mock_calls if "/rates/latest/" in str(c[1])]
    assert len(rate_calls) == 1  # three sensors, one request


async def test_refresh_after_the_interval(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    mock_api.clear_requests()
    new = {**LATEST, "data": {**LATEST["data"], "rates": {"EUR": 0.9, "GBP": 0.8, "JPY": 150.0}}}
    mock_api.get(f"{API_BASE_URL}/v1/rates/latest/USD", json=new)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=61))
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.exchangerates_dev_usd_eur").state) == 0.9


async def test_live_rates_missing_currency_is_unavailable(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_RATE_TYPE: "live"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    eur = hass.states.get("sensor.exchangerates_dev_usd_eur")
    assert float(eur.state) == 0.936
    assert eur.attributes["rate_type"] == "live"
    assert hass.states.get("sensor.exchangerates_dev_usd_jpy").state == STATE_UNAVAILABLE


async def test_api_down_at_start_retries(
    hass: HomeAssistant, aioclient_mock, entry: MockConfigEntry
) -> None:
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/latest/USD", status=500)
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_bad_key_starts_reauth(
    hass: HomeAssistant, aioclient_mock, entry: MockConfigEntry
) -> None:
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/latest/USD", status=401, json=BAD_KEY)
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = list(hass.config_entries.flow.async_progress_by_handler("exchangerates_dev"))
    assert [f["context"]["source"] for f in flows] == ["reauth"]


async def test_sensors_go_unavailable_when_a_refresh_fails_then_recover(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    mock_api.clear_requests()
    mock_api.get(f"{API_BASE_URL}/v1/rates/latest/USD", status=500)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=61))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.exchangerates_dev_usd_eur").state == STATE_UNAVAILABLE

    mock_api.clear_requests()
    mock_api.get(f"{API_BASE_URL}/v1/rates/latest/USD", json=LATEST)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=125))
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.exchangerates_dev_usd_eur").state) == 0.9355


async def test_unload(hass: HomeAssistant, mock_api, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_unique_ids_do_not_collide_between_bases(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    """USD->EUR and GBP->EUR are different sensors and must both exist."""
    mock_api.get(
        f"{API_BASE_URL}/v1/rates/latest/GBP",
        json={
            "success": True,
            "data": {"base": "GBP", "as_of": "2026-12-23T00:00:00Z", "rates": {"EUR": 1.2}},
        },
    )
    second = MockConfigEntry(
        domain="exchangerates_dev",
        unique_id="GBP",
        data={"api_key": "test-key-not-real", "base": "GBP"},
        options={"quotes": ["EUR"], "rate_type": "daily", "update_interval": 60},
    )
    entry.add_to_hass(hass)
    second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    ids = {e.unique_id for e in registry.entities.values() if e.platform == "exchangerates_dev"}
    assert f"{entry.entry_id}_EUR" in ids
    assert f"{second.entry_id}_EUR" in ids
    assert len(ids) == 4
    assert float(hass.states.get("sensor.exchangerates_dev_gbp_eur").state) == 1.2
    assert float(hass.states.get("sensor.exchangerates_dev_usd_eur").state) == 0.9355


async def test_removed_currency_loses_its_sensor(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.exchangerates_dev_usd_jpy") is not None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"quotes": ["EUR", "GBP"], "rate_type": "daily", "update_interval": 60},
    )
    await hass.async_block_till_done()
    assert hass.states.get("sensor.exchangerates_dev_usd_jpy") is None
    assert er.async_get(hass).async_get("sensor.exchangerates_dev_usd_jpy") is None
    assert hass.states.get("sensor.exchangerates_dev_usd_eur") is not None


async def test_rate_date_and_freshness_attributes(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    eur = hass.states.get("sensor.exchangerates_dev_usd_eur")
    gbp = hass.states.get("sensor.exchangerates_dev_usd_gbp")
    assert eur.attributes["rate_date"] == "2026-12-22"  # the fixture says EUR is a day old
    assert "rate_date" not in gbp.attributes
    assert "freshness" not in eur.attributes


async def test_live_freshness_attribute(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options={**entry.options, "rate_type": "live"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.exchangerates_dev_usd_eur").attributes["freshness"] == "current"


async def test_small_rate_state_is_not_rounded(hass: HomeAssistant, aioclient_mock) -> None:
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
    entry = MockConfigEntry(
        domain="exchangerates_dev",
        unique_id="VND",
        data={"api_key": "test-key-not-real", "base": "VND"},
        options={"quotes": ["USD"], "rate_type": "daily", "update_interval": 60},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.exchangerates_dev_vnd_usd").state) == 3.8290703e-05


async def test_403_at_start_retries_without_asking_for_a_new_key(
    hass: HomeAssistant, aioclient_mock, entry: MockConfigEntry
) -> None:
    aioclient_mock.get(
        f"{API_BASE_URL}/v1/rates/latest/USD",
        status=403,
        json={"success": False, "error": {"code": "forbidden", "message": "no"}},
    )
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not list(hass.config_entries.flow.async_progress_by_handler("exchangerates_dev"))


async def test_key_refused_while_running_starts_reauth_and_recovers(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    mock_api.clear_requests()
    mock_api.get(f"{API_BASE_URL}/v1/rates/latest/USD", status=401, json=BAD_KEY)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=61))
    await hass.async_block_till_done()
    flows = list(hass.config_entries.flow.async_progress_by_handler("exchangerates_dev"))
    assert [f["context"]["source"] for f in flows] == ["reauth"]

    mock_api.clear_requests()
    mock_api.get(f"{API_BASE_URL}/v1/rates/assets", json=ASSETS)
    mock_api.get(f"{API_BASE_URL}/v1/rates/latest/USD", json=LATEST)
    result = await hass.config_entries.flow.async_configure(flows[0]["flow_id"], {"api_key": "new"})
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data["api_key"] == "new"
    assert float(hass.states.get("sensor.exchangerates_dev_usd_eur").state) == 0.9355


async def test_key_never_appears_in_logs(
    hass: HomeAssistant, aioclient_mock, entry: MockConfigEntry, caplog
) -> None:
    import logging  # noqa: PLC0415

    caplog.set_level(logging.DEBUG)
    aioclient_mock.get(
        f"{API_BASE_URL}/v1/rates/latest/USD", exc=aiohttp.ClientConnectionError("boom")
    )
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    # Debug logging on, a failed set-up, and the request headers still never reach the log.
    assert "boom" in caplog.text
    assert TEST_KEY not in caplog.text
