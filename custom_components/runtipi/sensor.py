"""Sensors for the Runtipi integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import RuntipiDataUpdateCoordinator
from .entity import RuntipiEntity
from .models import RuntipiData

type RuntipiConfigEntry = ConfigEntry[RuntipiDataUpdateCoordinator]


@dataclass(frozen=True, kw_only=True)
class RuntipiSensorDescription(SensorEntityDescription):
    """Describe a Runtipi system sensor."""

    value_fn: Callable[[RuntipiData], str | int]


SENSORS: tuple[RuntipiSensorDescription, ...] = (
    RuntipiSensorDescription(
        key="current_version",
        translation_key="current_version",
        icon="mdi:cube-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.current_version,
    ),
    RuntipiSensorDescription(
        key="latest_version",
        translation_key="latest_version",
        icon="mdi:cube-scan",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.latest_version,
    ),
    RuntipiSensorDescription(
        key="installed_apps",
        translation_key="installed_apps",
        icon="mdi:apps",
        native_unit_of_measurement="apps",
        state_class="measurement",
        value_fn=lambda data: len(data.apps),
    ),
    RuntipiSensorDescription(
        key="apps_with_updates",
        translation_key="apps_with_updates",
        icon="mdi:update",
        native_unit_of_measurement="apps",
        state_class="measurement",
        value_fn=lambda data: len(data.apps_with_updates),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RuntipiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Runtipi sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        RuntipiSystemSensor(coordinator, description) for description in SENSORS
    )


class RuntipiSystemSensor(RuntipiEntity, SensorEntity):
    """System-level sensor for the Runtipi instance."""

    entity_description: RuntipiSensorDescription

    def __init__(
        self,
        coordinator: RuntipiDataUpdateCoordinator,
        description: RuntipiSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.client.base_url}_{description.key}"

    @property
    def native_value(self) -> str | int:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Expose the list of apps with pending updates."""
        if self.entity_description.key != "apps_with_updates":
            return {}
        return {
            "apps": ", ".join(
                app.name for app in self.coordinator.data.apps_with_updates
            )
        }