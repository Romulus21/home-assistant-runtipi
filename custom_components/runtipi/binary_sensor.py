"""Binary sensors for the Runtipi integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import RuntipiDataUpdateCoordinator
from .entity import RuntipiEntity
from .models import RuntipiApp, RuntipiData

type RuntipiConfigEntry = ConfigEntry[RuntipiDataUpdateCoordinator]


@dataclass(frozen=True, kw_only=True)
class RuntipiBinarySensorDescription(BinarySensorEntityDescription):
    """Describe a Runtipi system binary sensor."""

    value_fn: Callable[[RuntipiData], bool]


BINARY_SENSORS: tuple[RuntipiBinarySensorDescription, ...] = (
    RuntipiBinarySensorDescription(
        key="system_update",
        translation_key="system_update",
        device_class=BinarySensorDeviceClass.UPDATE,
        value_fn=lambda data: data.system_update_available,
    ),
    RuntipiBinarySensorDescription(
        key="app_updates",
        translation_key="app_updates",
        icon="mdi:package-up",
        value_fn=lambda data: len(data.apps_with_updates) > 0,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RuntipiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Runtipi binary sensors."""
    coordinator = entry.runtime_data

    entities: list[BinarySensorEntity] = [
        RuntipiSystemBinarySensor(coordinator, description)
        for description in BINARY_SENSORS
    ]

    known_apps: set[str] = set()
    for app in coordinator.data.apps:
        known_apps.add(app.urn)
        entities.append(RuntipiAppUpdateBinarySensor(coordinator, app))
    async_add_entities(entities)

    def _add_new_apps() -> None:
        new_entities: list[BinarySensorEntity] = []
        for app in coordinator.data.apps:
            if app.urn in known_apps:
                continue
            known_apps.add(app.urn)
            new_entities.append(RuntipiAppUpdateBinarySensor(coordinator, app))
        if new_entities:
            async_add_entities(new_entities)

    entry.async_on_unload(coordinator.async_add_listener(_add_new_apps))


class RuntipiSystemBinarySensor(RuntipiEntity, BinarySensorEntity):
    """System-level binary sensor for the Runtipi instance."""

    entity_description: RuntipiBinarySensorDescription

    def __init__(
        self,
        coordinator: RuntipiDataUpdateCoordinator,
        description: RuntipiBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.client.base_url}_{description.key}"

    @property
    def is_on(self) -> bool:
        """Return the sensor state."""
        return self.entity_description.value_fn(self.coordinator.data)


class RuntipiAppUpdateBinarySensor(RuntipiEntity, BinarySensorEntity):
    """Report whether an installed app has a newer version available."""

    _attr_device_class = BinarySensorDeviceClass.UPDATE

    def __init__(
        self, coordinator: RuntipiDataUpdateCoordinator, app: RuntipiApp
    ) -> None:
        super().__init__(coordinator)
        self._urn = app.urn
        self._attr_unique_id = (
            f"{coordinator.client.base_url}_app_{app.urn}_update_available"
        )

    @property
    def _app(self) -> RuntipiApp | None:
        for app in self.coordinator.data.apps:
            if app.urn == self._urn:
                return app
        return None

    @property
    def available(self) -> bool:
        """Return True if the app still exists."""
        return self._app is not None

    @property
    def name(self) -> str:
        """Return a readable name for the app."""
        app = self._app
        return app.name if app else self._urn

    @property
    def is_on(self) -> bool:
        """Return True when an update is available."""
        app = self._app
        return app.update_available if app else False

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Expose the app version information."""
        app = self._app
        if not app:
            return {}
        return {
            "urn": app.urn,
            "status": app.status,
            "installed_version": str(app.installed_version),
            "latest_version": str(app.latest_version),
        }