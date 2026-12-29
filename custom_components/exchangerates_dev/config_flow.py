"""Config flow for the exchangerates.dev integration."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, override

import probatio
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_API_KEY, CONF_BASE
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    ExchangeRatesAccessError,
    ExchangeRatesAuthError,
    ExchangeRatesClient,
    ExchangeRatesError,
    ExchangeRatesLimitError,
)
from .const import (
    CONF_QUOTES,
    CONF_RATE_TYPE,
    CONF_UPDATE_INTERVAL,
    DEFAULT_BASE,
    DEFAULT_QUOTES,
    DEFAULT_RATE_TYPE,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    LOGGER,
    MAX_UPDATE_INTERVAL,
    MIN_UPDATE_INTERVAL,
    RATE_TYPES,
)
from .coordinator import ExchangeRatesConfigEntry

API_KEY_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_API_KEY): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        )
    }
)


def _currency_selector(currencies: Mapping[str, str], *, multiple: bool) -> SelectSelector:
    """A drop-down of "EUR - Euro" style entries."""
    return SelectSelector(
        SelectSelectorConfig(
            options=[
                {"value": code, "label": f"{code} - {name}"}
                for code, name in sorted(currencies.items())
            ],
            multiple=multiple,
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


def _rate_settings(defaults: Mapping[str, Any]) -> dict[Any, Any]:
    """The settings both the first set-up and the options form ask for."""
    return {
        probatio.Required(
            CONF_RATE_TYPE, default=defaults.get(CONF_RATE_TYPE, DEFAULT_RATE_TYPE)
        ): SelectSelector(
            SelectSelectorConfig(
                options=RATE_TYPES,
                translation_key=CONF_RATE_TYPE,
                mode=SelectSelectorMode.DROPDOWN,
            )
        ),
        probatio.Required(
            CONF_UPDATE_INTERVAL,
            default=defaults.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL),
        ): NumberSelector(
            NumberSelectorConfig(
                min=MIN_UPDATE_INTERVAL,
                max=MAX_UPDATE_INTERVAL,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement="min",
            )
        ),
    }


def _clean(user_input: Mapping[str, Any]) -> dict[str, Any]:
    """Store the interval as a whole number of minutes."""
    cleaned = dict(user_input)
    cleaned[CONF_UPDATE_INTERVAL] = int(cleaned[CONF_UPDATE_INTERVAL])
    return cleaned


class ExchangeRatesConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the API key, then for the currencies."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialise the flow."""
        self._api_key = ""
        self._currencies: dict[str, str] = {}

    async def _check_key(self, api_key: str) -> tuple[dict[str, str], str | None]:
        """Fetch the currency list with this key. Returns (currencies, error)."""
        client = ExchangeRatesClient(async_get_clientsession(self.hass), api_key)
        try:
            return await client.get_currencies(), None
        except ExchangeRatesAuthError:
            return {}, "invalid_auth"
        except ExchangeRatesAccessError:
            return {}, "access_denied"
        except ExchangeRatesLimitError:
            return {}, "rate_limited"
        except ExchangeRatesError:
            return {}, "cannot_connect"
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unexpected exception")
            return {}, "unknown"

    @override
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the API key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            currencies, error = await self._check_key(api_key)
            if error is None:
                self._api_key = api_key
                self._currencies = currencies
                return await self.async_step_currencies()
            errors["base"] = error
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(API_KEY_SCHEMA, user_input),
            description_placeholders={"signup": "https://exchangerates.dev/signup"},
            errors=errors,
        )

    async def async_step_currencies(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the base currency, the currencies to show and how often to refresh."""
        errors: dict[str, str] = {}
        if user_input is not None:
            base = user_input[CONF_BASE]
            if not user_input[CONF_QUOTES]:
                errors[CONF_QUOTES] = "no_quotes"
            else:
                await self.async_set_unique_id(base)
                self._abort_if_unique_id_configured()
                options = _clean(user_input)
                del options[CONF_BASE]
                return self.async_create_entry(
                    title=f"exchangerates.dev {base}",
                    data={CONF_API_KEY: self._api_key, CONF_BASE: base},
                    options=options,
                )
        defaults = user_input or {}
        schema = probatio.Schema(
            {
                probatio.Required(
                    CONF_BASE, default=defaults.get(CONF_BASE, DEFAULT_BASE)
                ): _currency_selector(self._currencies, multiple=False),
                probatio.Required(
                    CONF_QUOTES, default=defaults.get(CONF_QUOTES, DEFAULT_QUOTES)
                ): _currency_selector(self._currencies, multiple=True),
                **_rate_settings(defaults),
            }
        )
        return self.async_show_form(step_id="currencies", data_schema=schema, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The API key stopped working: ask for a new one."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new API key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            _, error = await self._check_key(api_key)
            if error is None:
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(), data_updates={CONF_API_KEY: api_key}
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=API_KEY_SCHEMA,
            description_placeholders={"signup": "https://exchangerates.dev/signup"},
            errors=errors,
        )

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: ExchangeRatesConfigEntry) -> ExchangeRatesOptionsFlow:
        """Return the options flow."""
        return ExchangeRatesOptionsFlow()


class ExchangeRatesOptionsFlow(OptionsFlowWithReload):
    """Change the currencies, the kind of rate or the refresh time."""

    def __init__(self) -> None:
        """Initialise the flow."""
        self._currencies: dict[str, str] = {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the settings."""
        client = ExchangeRatesClient(
            async_get_clientsession(self.hass), self.config_entry.data[CONF_API_KEY]
        )
        if not self._currencies:  # fetched once per visit to the form, not on every submit
            try:
                self._currencies = await client.get_currencies()
            except ExchangeRatesAuthError:
                return self.async_abort(reason="invalid_auth")
            except ExchangeRatesAccessError:
                return self.async_abort(reason="access_denied")
            except ExchangeRatesLimitError:
                return self.async_abort(reason="rate_limited")
            except ExchangeRatesError:
                return self.async_abort(reason="cannot_connect")
        currencies = self._currencies

        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_QUOTES]:
                return self.async_create_entry(data=_clean(user_input))
            errors[CONF_QUOTES] = "no_quotes"

        defaults = user_input or self.config_entry.options
        # A saved currency that has since been retired is no longer in the list.
        saved = [q for q in defaults.get(CONF_QUOTES, DEFAULT_QUOTES) if q in currencies]
        schema = probatio.Schema(
            {
                probatio.Required(CONF_QUOTES, default=saved): _currency_selector(
                    currencies, multiple=True
                ),
                **_rate_settings(defaults),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
