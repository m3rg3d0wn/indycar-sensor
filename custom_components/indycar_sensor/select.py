"""Select entity (Demo Flag selector) for IndyCar Sensor."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEMO_FLAGS, DOMAIN
from .coordinator import IndyCarDataCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up IndyCar select entities."""
    coordinator: IndyCarDataCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([IndyCarDemoFlagSelect(coordinator)])


class IndyCarDemoFlagSelect(CoordinatorEntity[IndyCarDataCoordinator], SelectEntity):
    """Select which flag state Demo Mode simulates."""

    _attr_has_entity_name = True
    _attr_name = "Demo flag"
    _attr_icon = "mdi:flag-triangle"
    _attr_options = DEMO_FLAGS

    def __init__(self, coordinator: IndyCarDataCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_{coordinator.series_key}_demo_flag"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.series_key)},
            name=coordinator.meta["name"],
            manufacturer="INDYCAR",
            model=coordinator.meta["label"],
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def current_option(self) -> str:
        return self.coordinator.demo_flag

    async def async_select_option(self, option: str) -> None:
        if option in DEMO_FLAGS:
            self.coordinator.demo_flag = option
            await self.coordinator.async_request_refresh()
