"""One sensor per chosen currency: how much of it one unit of the base buys."""

from __future__ import annotations

from typing import Any, override

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_QUOTES, DEFAULT_QUOTES, DOMAIN
from .coordinator import ExchangeRatesConfigEntry, ExchangeRatesCoordinator

PARALLEL_UPDATES = 0
ATTRIBUTION = "Rates from exchangerates.dev"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ExchangeRatesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the rate sensors."""
    quotes: list[str] = entry.options.get(CONF_QUOTES, DEFAULT_QUOTES)
    coordinator = entry.runtime_data

    # A currency taken out in the options form must not leave a dead sensor behind.
    registry = er.async_get(hass)
    wanted = {f"{entry.entry_id}_{quote}" for quote in quotes}
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id not in wanted:
            registry.async_remove(entity.entity_id)

    async_add_entities(ExchangeRateSensor(entry, coordinator, quote) for quote in quotes)


class ExchangeRateSensor(CoordinatorEntity[ExchangeRatesCoordinator], SensorEntity):
    """The rate from the base currency to one quote currency."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        entry: ExchangeRatesConfigEntry,
        coordinator: ExchangeRatesCoordinator,
        quote: str,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator)
        self._quote = quote
        self._attr_name = quote
        self._attr_native_unit_of_measurement = quote
        self._attr_unique_id = f"{entry.entry_id}_{quote}"
        self._attr_device_info = DeviceInfo(
            entry_type=DeviceEntryType.SERVICE,
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer="exchangerates.dev",
            name=f"exchangerates.dev {coordinator.base}",
        )

    @property
    @override
    def available(self) -> bool:
        """Unavailable when the last refresh failed, or the rate is missing.

        Live rates cover fewer currencies than daily rates, so a chosen currency
        can be missing from a live reply.
        """
        return super().available and self._quote in self.coordinator.data.rates

    @property
    @override
    def native_value(self) -> float | None:
        """Return the rate."""
        return self.coordinator.data.rates.get(self._quote)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Say which base the rate is for and when the rate is from.

        `as_of` is when the API took its snapshot. A daily rate can be older than that
        for one currency (a market that was closed); `rate_date` is then the real date.
        """
        data = self.coordinator.data
        attributes: dict[str, Any] = {
            "base_currency": data.base,
            "as_of": data.as_of,
            "rate_type": "live" if self.coordinator.live else "daily",
        }
        if self._quote in data.fallback_dates:
            attributes["rate_date"] = data.fallback_dates[self._quote]
        if data.freshness is not None:
            attributes["freshness"] = data.freshness
        return attributes
