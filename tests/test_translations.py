"""Every form field has a label and a description; the manifest has what HACS needs."""

from __future__ import annotations

import json
from pathlib import Path

from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.exchangerates_dev.const import DOMAIN

PKG = Path(__file__).resolve().parent.parent / "custom_components" / DOMAIN
EN = json.loads((PKG / "translations" / "en.json").read_text())


def _fields(form: dict) -> set[str]:
    return {str(key) for key in form["data_schema"].schema}


def _check(section: dict, step_id: str, form: dict) -> None:
    step = section["step"][step_id]
    fields = _fields(form)
    assert fields == set(step["data"]), f"{step_id}: labels do not match fields"
    assert fields == set(step.get("data_description", {})), f"{step_id}: descriptions missing"


async def test_user_and_currencies_forms_are_translated(hass: HomeAssistant, mock_api) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert _fields(result) == set(EN["config"]["step"]["user"]["data"])
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "test-key-not-real"}
    )
    _check(EN["config"], "currencies", result)


async def test_options_form_is_translated(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    _check(EN["options"], "init", result)


def test_every_error_and_abort_reason_used_has_a_text() -> None:
    source = (PKG / "config_flow.py").read_text()
    for reason in (
        "invalid_auth",
        "cannot_connect",
        "unknown",
        "no_quotes",
        "access_denied",
        "rate_limited",
    ):
        assert reason in EN["config"]["error"]
        assert f'"{reason}"' in source
    assert (
        "already_configured" in EN["config"]["abort"]
    )  # reauth_successful is Home Assistant's own
    for reason in ("cannot_connect", "invalid_auth", "access_denied", "rate_limited"):
        assert reason in EN["options"]["abort"]
    assert "no_quotes" in EN["options"]["error"]


def test_manifest_has_what_hacs_needs() -> None:
    manifest = json.loads((PKG / "manifest.json").read_text())
    for key in ("domain", "documentation", "issue_tracker", "codeowners", "name", "version"):
        assert manifest.get(key), key
    assert manifest["domain"] == DOMAIN
    assert (PKG / "brand" / "icon.png").exists()
    hacs = json.loads((PKG.parent.parent / "hacs.json").read_text())
    assert hacs["name"]


async def test_reauth_form_is_translated(
    hass: HomeAssistant, mock_api, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    assert _fields(result) == set(EN["config"]["step"]["reauth_confirm"]["data"])
