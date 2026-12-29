"""The set-up, re-authentication and options forms."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY, CONF_BASE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.exchangerates_dev.const import (
    API_BASE_URL,
    CONF_QUOTES,
    CONF_RATE_TYPE,
    CONF_UPDATE_INTERVAL,
    DOMAIN,
)

from .conftest import ASSETS, BAD_KEY, TEST_KEY


async def _start(hass: HomeAssistant):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def test_full_flow(hass: HomeAssistant, mock_api) -> None:
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: TEST_KEY}
    )
    assert result["step_id"] == "currencies"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_BASE: "USD",
            CONF_QUOTES: ["EUR", "GBP"],
            CONF_RATE_TYPE: "live",
            CONF_UPDATE_INTERVAL: 15.0,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "exchangerates.dev USD"
    assert result["data"] == {CONF_API_KEY: TEST_KEY, CONF_BASE: "USD"}
    assert result["options"] == {
        CONF_QUOTES: ["EUR", "GBP"],
        CONF_RATE_TYPE: "live",
        CONF_UPDATE_INTERVAL: 15,
    }
    assert isinstance(result["options"][CONF_UPDATE_INTERVAL], int)
    assert result["result"].unique_id == "USD"
    await hass.async_block_till_done()


async def test_invalid_key(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/assets", status=401, json=BAD_KEY)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "wrong"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}

    # Fixing the key lets the same form carry on.
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/assets", json=ASSETS)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: TEST_KEY}
    )
    assert result["step_id"] == "currencies"


async def test_cannot_connect(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/assets", status=500)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: TEST_KEY}
    )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_no_quotes_is_refused(hass: HomeAssistant, mock_api) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: TEST_KEY}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_BASE: "USD", CONF_QUOTES: [], CONF_RATE_TYPE: "daily", CONF_UPDATE_INTERVAL: 60},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_QUOTES: "no_quotes"}


async def test_second_set_up_for_same_base_is_refused(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: TEST_KEY}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_BASE: "USD", CONF_QUOTES: ["EUR"], CONF_RATE_TYPE: "daily", CONF_UPDATE_INTERVAL: 60},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth(hass: HomeAssistant, mock_api, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "a-new-key"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_API_KEY] == "a-new-key"
    assert entry.data[CONF_BASE] == "USD"


async def test_reauth_with_bad_key(
    hass: HomeAssistant, aioclient_mock, entry: MockConfigEntry
) -> None:
    aioclient_mock.get(f"{API_BASE_URL}/v1/rates/assets", status=401, json=BAD_KEY)
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "still-wrong"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}
    assert entry.data[CONF_API_KEY] == TEST_KEY


async def test_options_change_currencies_and_reload(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.exchangerates_dev_usd_jpy") is not None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_QUOTES: ["EUR"], CONF_RATE_TYPE: "live", CONF_UPDATE_INTERVAL: 30},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    assert entry.options[CONF_QUOTES] == ["EUR"]
    assert entry.options[CONF_RATE_TYPE] == "live"
    assert entry.runtime_data.live is True
    assert entry.runtime_data.update_interval.total_seconds() == 30 * 60


async def test_options_no_quotes_refused(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_QUOTES: [], CONF_RATE_TYPE: "daily", CONF_UPDATE_INTERVAL: 60},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_QUOTES: "no_quotes"}


async def test_options_abort_when_api_down(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    mock_api.clear_requests()
    mock_api.get(f"{API_BASE_URL}/v1/rates/assets", status=500)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


async def test_rate_limited_and_access_denied_have_their_own_errors(
    hass: HomeAssistant, aioclient_mock
) -> None:
    for status, expected in ((429, "rate_limited"), (403, "access_denied")):
        aioclient_mock.clear_requests()
        aioclient_mock.get(f"{API_BASE_URL}/v1/rates/assets", status=status, json=BAD_KEY)
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_KEY: TEST_KEY}
        )
        assert result["errors"] == {"base": expected}


async def test_pasted_key_is_trimmed(hass: HomeAssistant, mock_api) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: f"  {TEST_KEY}\n"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_BASE: "USD", CONF_QUOTES: ["EUR"], CONF_RATE_TYPE: "daily", CONF_UPDATE_INTERVAL: 60},
    )
    assert result["data"][CONF_API_KEY] == TEST_KEY
    assert mock_api.mock_calls[0][3]["X-API-Key"] == TEST_KEY


async def test_options_abort_reasons(hass: HomeAssistant, mock_api, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    for status, reason in ((401, "invalid_auth"), (403, "access_denied"), (429, "rate_limited")):
        mock_api.clear_requests()
        mock_api.get(f"{API_BASE_URL}/v1/rates/assets", status=status, json=BAD_KEY)
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == reason


async def test_options_form_fetches_the_list_once_even_after_a_mistake(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    mock_api.clear_requests()
    mock_api.get(f"{API_BASE_URL}/v1/rates/assets", json=ASSETS)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_QUOTES: [], CONF_RATE_TYPE: "daily", CONF_UPDATE_INTERVAL: 60},
    )
    assert result["errors"] == {CONF_QUOTES: "no_quotes"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_QUOTES: ["EUR"], CONF_RATE_TYPE: "daily", CONF_UPDATE_INTERVAL: 60},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assets_calls = [c for c in mock_api.mock_calls if "/rates/assets" in str(c[1])]
    assert len(assets_calls) == 1


async def test_options_form_survives_a_retired_saved_currency(
    hass: HomeAssistant, mock_api
) -> None:
    """A saved quote that is no longer listed (retired) must not block saving."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="USD",
        data={CONF_API_KEY: TEST_KEY, CONF_BASE: "USD"},
        options={CONF_QUOTES: ["EUR", "DEM"], CONF_RATE_TYPE: "daily", CONF_UPDATE_INTERVAL: 60},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    default = next(k.default() for k in result["data_schema"].schema if str(k) == CONF_QUOTES)
    assert default == ["EUR"]
