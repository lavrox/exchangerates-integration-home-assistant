"""Whole-integration test against the real API. Skipped unless XR_API_KEY is set.

    XR_API_KEY=... pytest tests/test_live.py --tb=line -q

Use --tb=line or --tb=no: a long traceback could print the key.
Makes 4 requests: currency list, then daily rates at set-up, and the same list and
live rates for the options step. (Errors never count.)
"""

from __future__ import annotations

import os
import socket
from unittest.mock import patch

import aiohttp
import pytest
import pytest_socket
from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY, CONF_BASE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.plugins import _real_getaddrinfo

from custom_components.exchangerates_dev.const import (
    CONF_QUOTES,
    CONF_RATE_TYPE,
    CONF_UPDATE_INTERVAL,
    DOMAIN,
)


class _RealResolver(aiohttp.abc.AbstractResolver):
    """Resolve names with the real resolver the test harness has switched off."""

    async def resolve(self, host, port=0, family=socket.AF_INET):
        infos = _real_getaddrinfo(host, port, family=family, type=socket.SOCK_STREAM)
        return [
            {
                "hostname": host,
                "host": i[4][0],
                "port": port,
                "family": i[0],
                "proto": 0,
                "flags": 0,
            }
            for i in infos
        ]

    async def close(self) -> None:
        """Nothing to close."""


pytestmark = pytest.mark.skipif(not os.environ.get("XR_API_KEY"), reason="XR_API_KEY not set")


@pytest.fixture(autouse=True)
async def _real_network(hass):
    """Allow real sockets in this file only, with a plain HTTP session.

    The test harness's own resolver is bound to another event loop, so the
    integration is handed an ordinary aiohttp session instead.
    """
    pytest_socket.enable_socket()
    socket.socket.connect = pytest_socket._true_connect  # noqa: SLF001
    connector = aiohttp.TCPConnector(resolver=_RealResolver())
    async with aiohttp.ClientSession(connector=connector) as session:
        with (
            patch(
                "custom_components.exchangerates_dev.config_flow.async_get_clientsession",
                return_value=session,
            ),
            patch(
                "custom_components.exchangerates_dev.coordinator.async_get_clientsession",
                return_value=session,
            ),
        ):
            yield


async def test_live_flow_setup_and_options(hass: HomeAssistant) -> None:
    key = os.environ["XR_API_KEY"]
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: key})
    assert result["step_id"] == "currencies"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_BASE: "USD",
            CONF_QUOTES: ["EUR", "GBP", "JPY"],
            CONF_RATE_TYPE: "daily",
            CONF_UPDATE_INTERVAL: 60,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    eur = hass.states.get("sensor.exchangerates_dev_usd_eur")
    assert eur is not None and 0.3 < float(eur.state) < 3, "EUR per USD should be near 1"
    assert 50 < float(hass.states.get("sensor.exchangerates_dev_usd_jpy").state) < 400
    assert eur.attributes["unit_of_measurement"] == "EUR"
    assert eur.attributes["as_of"].startswith("20")

    entry = result["result"]
    options = await hass.config_entries.options.async_init(entry.entry_id)
    options = await hass.config_entries.options.async_configure(
        options["flow_id"],
        {CONF_QUOTES: ["EUR"], CONF_RATE_TYPE: "live", CONF_UPDATE_INTERVAL: 5},
    )
    assert options["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    live_eur = hass.states.get("sensor.exchangerates_dev_usd_eur")
    assert live_eur.attributes["rate_type"] == "live"
    assert 0.3 < float(live_eur.state) < 3
