"""Sensors for the IndyCar Sensor integration."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import IndyCarDataCoordinator


@dataclass(frozen=True, kw_only=True)
class IndyCarSensorDescription(SensorEntityDescription):
    """Describe an IndyCar sensor entity."""

    value_fn: Callable[[dict[str, Any]], Any]
    attrs_fn: Callable[[dict[str, Any]], dict[str, Any]]


def _top_entry(data: dict[str, Any], idx: int) -> dict[str, Any]:
    rows = data.get("top_three") or []
    return rows[idx] if idx < len(rows) else {}


SENSORS: tuple[IndyCarSensorDescription, ...] = (
    IndyCarSensorDescription(
        key="flag_status",
        name="Flag status",
        icon="mdi:flag-variant",
        value_fn=lambda d: d.get("flag_status", "INACTIVE"),
        attrs_fn=lambda d: {
            "cautions": d.get("cautions", 0),
            "lead_changes": d.get("lead_changes", 0),
            "race_name": d.get("race_name"),
            "track_name": d.get("track_name"),
            "track_type": d.get("track_type"),
            "race_control": d.get("race_control"),
            "series": d.get("series"),
            "data_source": d.get("data_source", "auto"),
            "demo_mode": d.get("demo_mode", False),
        },
    ),
    IndyCarSensorDescription(
        key="session_status",
        name="Session status",
        icon="mdi:timer-play",
        value_fn=lambda d: d.get("session_status", "idle"),
        attrs_fn=lambda d: {
            "run_name": d.get("run_name"),
            "run_type": d.get("run_type"),
            "race_name": d.get("race_name"),
            "track_name": d.get("track_name"),
            "track_type": d.get("track_type"),
            "series": d.get("series"),
            "data_source": d.get("data_source", "auto"),
            "demo_mode": d.get("demo_mode", False),
        },
    ),
    IndyCarSensorDescription(
        key="lap_count",
        name="Lap count",
        icon="mdi:counter",
        value_fn=lambda d: d.get("lap_number", 0),
        attrs_fn=lambda d: {
            "laps_in_race": d.get("laps_in_race", 0),
            "laps_to_go": d.get("laps_to_go", 0),
        },
    ),
    IndyCarSensorDescription(
        key="top_three_p1",
        name="Top three P1",
        icon="mdi:trophy",
        value_fn=lambda d: _top_entry(d, 0).get("tla") or "unknown",
        attrs_fn=lambda d: _top_entry(d, 0),
    ),
    IndyCarSensorDescription(
        key="top_three_p2",
        name="Top three P2",
        icon="mdi:trophy-outline",
        value_fn=lambda d: _top_entry(d, 1).get("tla") or "unknown",
        attrs_fn=lambda d: _top_entry(d, 1),
    ),
    IndyCarSensorDescription(
        key="top_three_p3",
        name="Top three P3",
        icon="mdi:trophy-outline",
        value_fn=lambda d: _top_entry(d, 2).get("tla") or "unknown",
        attrs_fn=lambda d: _top_entry(d, 2),
    ),
    IndyCarSensorDescription(
        key="next_race",
        name="Next race",
        icon="mdi:calendar-clock",
        value_fn=lambda d: (d.get("next_race") or {}).get("race_date_utc") or "unknown",
        attrs_fn=lambda d: dict(d.get("next_race") or {}),
    ),
    IndyCarSensorDescription(
        key="last_race_results",
        name="Last race results",
        icon="mdi:flag-checkered",
        value_fn=lambda d: (d.get("last_race") or {}).get("winner") or "unknown",
        attrs_fn=lambda d: dict(d.get("last_race") or {}),
    ),
    IndyCarSensorDescription(
        key="driver_standings",
        name="Driver standings",
        icon="mdi:podium",
        value_fn=lambda d: len(d.get("driver_standings") or []),
        attrs_fn=lambda d: {
            "driver_standings": d.get("driver_standings") or [],
            "engine_standings": d.get("engine_standings") or [],
        },
    ),
    IndyCarSensorDescription(
        key="season_schedule",
        name="Season schedule",
        icon="mdi:calendar-multiselect",
        value_fn=lambda d: len(d.get("season_races") or []),
        attrs_fn=lambda d: {
            "series": d.get("series"),
            "races": d.get("season_races") or [],
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up IndyCar sensors for a series."""
    coordinator: IndyCarDataCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(IndyCarSensorEntity(coordinator, desc) for desc in SENSORS)


class IndyCarSensorEntity(CoordinatorEntity[IndyCarDataCoordinator], SensorEntity):
    """Representation of an IndyCar sensor."""

    _attr_has_entity_name = True
    entity_description: IndyCarSensorDescription

    def __init__(
        self, coordinator: IndyCarDataCoordinator, description: IndyCarSensorDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{DOMAIN}_{coordinator.series_key}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.series_key)},
            name=coordinator.meta["name"],
            manufacturer="INDYCAR",
            model=coordinator.meta["label"],
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data or {})

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.entity_description.attrs_fn(self.coordinator.data or {})
