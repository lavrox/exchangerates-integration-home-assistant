"""Fetch the rates for one base currency."""

from __future__ import annotations

from datetime import timedelta
from typing import override

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, CONF_BASE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    ExchangeRatesAuthError,
    ExchangeRatesClient,
    ExchangeRatesError,
    Rates,
)
from .const import (
    CONF_RATE_TYPE,
    CONF_UPDATE_INTERVAL,
    DEFAULT_RATE_TYPE,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    LOGGER,
    RATE_TYPE_LIVE,
)

type ExchangeRatesConfigEntry = ConfigEntry[ExchangeRatesCoordinator]


class ExchangeRatesCoordinator(DataUpdateCoordinator[Rates]):
    """One request per refresh, whatever number of currencies is shown."""

    config_entry: ExchangeRatesConfigEntry

    def __init__(self, hass: HomeAssistant, config_entry: ExchangeRatesConfigEntry) -> None:
        """Initialise the coordinator."""
        minutes = config_entry.options.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL)
        super().__init__(
            hass,
            LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN} {config_entry.data[CONF_BASE]}",
            update_interval=timedelta(minutes=minutes),
        )
        self.base: str = config_entry.data[CONF_BASE]
        self.live: bool = (
            config_entry.options.get(CONF_RATE_TYPE, DEFAULT_RATE_TYPE) == RATE_TYPE_LIVE
        )
        self.client = ExchangeRatesClient(
            async_get_clientsession(hass), config_entry.data[CONF_API_KEY]
        )

    @override
    async def _async_update_data(self) -> Rates:
        """Fetch the latest rates."""
        try:
            return await self.client.get_rates(self.base, live=self.live)
        except ExchangeRatesAuthError as err:
            raise ConfigEntryAuthFailed(err) from err
        except ExchangeRatesError as err:
            raise UpdateFailed(err) from err
