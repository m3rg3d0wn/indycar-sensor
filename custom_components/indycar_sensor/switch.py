"""Switch entities (Demo Mode & Live No-Spoiler Mode) for IndyCar Sensor."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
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
    """Set up IndyCar switches."""
    coordinator: IndyCarDataCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            IndyCarDemoModeSwitch(coordinator),
            IndyCarNoSpoilerSwitch(coordinator),
        ]
    )


class _IndyCarBaseSwitch(CoordinatorEntity[IndyCarDataCoordinator], SwitchEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: IndyCarDataCoordinator, key: str, name: str, icon: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_{coordinator.series_key}_{key}"
        self._attr_name = name
        self._attr_icon = icon
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.series_key)},
            name=coordinator.meta["name"],
            manufacturer="INDYCAR",
            model=coordinator.meta["label"],
            entry_type=DeviceEntryType.SERVICE,
        )


class IndyCarDemoModeSwitch(_IndyCarBaseSwitch):
    """Toggle built-in simulated live race mode for offseason testing."""

    def __init__(self, coordinator: IndyCarDataCoordinator) -> None:
        super().__init__(coordinator, "demo_mode", "Demo mode", "mdi:play-box-outline")

    @property
    def is_on(self) -> bool:
        return self.coordinator.demo_mode

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.coordinator.demo_mode = True
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.coordinator.demo_mode = False
        await self.coordinator.async_request_refresh()


class IndyCarNoSpoilerSwitch(_IndyCarBaseSwitch):
    """Pause live timing updates during sessions to prevent spoilers & light triggers."""

    def __init__(self, coordinator: IndyCarDataCoordinator) -> None:
        super().__init__(coordinator, "no_spoiler_mode", "No spoiler mode", "mdi:shield-lock")

    @property
    def is_on(self) -> bool:
        return self.coordinator.no_spoiler_mode

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.coordinator.no_spoiler_mode = True
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.coordinator.no_spoiler_mode = False
        await self.coordinator.async_request_refresh()
