"""Number entity (Live TV broadcast delay) for IndyCar Sensor."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import IndyCarDataCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up IndyCar number entities."""
    coordinator: IndyCarDataCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([IndyCarLiveDelayNumber(coordinator)])


class IndyCarLiveDelayNumber(CoordinatorEntity[IndyCarDataCoordinator], NumberEntity):
    """Broadcast sync delay in seconds for live telemetry & flag lights."""

    _attr_has_entity_name = True
    _attr_name = "Live delay"
    _attr_icon = "mdi:timer-sand"
    _attr_native_min_value = 0
    _attr_native_max_value = 300
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: IndyCarDataCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_{coordinator.series_key}_live_delay"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.series_key)},
            name=coordinator.meta["name"],
            manufacturer="INDYCAR",
            model=coordinator.meta["label"],
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> float:
        return float(self.coordinator.live_delay)

    async def async_set_native_value(self, value: float) -> None:
        self.coordinator.live_delay = max(0, min(300, int(round(value))))
        self.async_write_ha_state()
