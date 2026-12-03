"""Update entities for the Runtipi integration.

These entities surface in Home Assistant's native "Updates" panel
(Settings → Updates / the dashboard), so pending system and app updates are
visible without adding custom cards.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.update import (
    UpdateDeviceClass,
    UpdateEntity,
    UpdateEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import RuntipiError
from .const import DOMAIN
from .coordinator import RuntipiDataUpdateCoordinator
from .entity import RuntipiEntity
from .models import RuntipiApp

_LOGGER = logging.getLogger(__name__)

type RuntipiConfigEntry = ConfigEntry[RuntipiDataUpdateCoordinator]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RuntipiConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Runtipi update entities."""
    coordinator = entry.runtime_data

    entities: list[UpdateEntity] = [RuntipiSystemUpdateEntity(coordinator)]

    known_apps: set[str] = set()
    for app in coordinator.data.apps:
        known_apps.add(app.urn)
        entities.append(RuntipiAppUpdateEntity(coordinator, app.urn))
    async_add_entities(entities)

    def _add_new_apps() -> None:
        new_entities: list[UpdateEntity] = []
        for app in coordinator.data.apps:
            if app.urn in known_apps:
                continue
            known_apps.add(app.urn)
            new_entities.append(RuntipiAppUpdateEntity(coordinator, app.urn))
        if new_entities:
            async_add_entities(new_entities)

    entry.async_on_unload(coordinator.async_add_listener(_add_new_apps))


class RuntipiSystemUpdateEntity(RuntipiEntity, UpdateEntity):
    """Update entity for the Runtipi system itself.

    Runtipi exposes the current and latest release through its API but has no
    remote upgrade endpoint, so this entity only reports availability.
    """

    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_supported_features = UpdateEntityFeature(0)

    def __init__(self, coordinator: RuntipiDataUpdateCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.client.base_url}_system_update"
        self._attr_name = "System"

    @property
    def installed_version(self) -> str:
        """Return the installed Runtipi version."""
        return self.coordinator.data.current_version

    @property
    def latest_version(self) -> str:
        """Return the latest Runtipi version available."""
        return self.coordinator.data.latest_version


class RuntipiAppUpdateEntity(RuntipiEntity, UpdateEntity):
    """Update entity for a single installed app, with an install button."""

    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_supported_features = UpdateEntityFeature.INSTALL
    _attr_has_entity_name = False

    def __init__(self, coordinator: RuntipiDataUpdateCoordinator, urn: str) -> None:
        super().__init__(coordinator)
        self._urn = urn
        self._attr_unique_id = f"{coordinator.client.base_url}_app_{urn}_update"
        self._attr_name = self._app.name if self._app else urn

    @property
    def _app(self) -> RuntipiApp | None:
        for app in self.coordinator.data.apps:
            if app.urn == self._urn:
                return app
        return None

    @property
    def available(self) -> bool:
        """Return True while the app is still installed."""
        return self._app is not None

    @property
    def installed_version(self) -> str:
        """Return the installed app version."""
        app = self._app
        return str(app.installed_version) if app else "unknown"

    @property
    def latest_version(self) -> str:
        """Return the latest app version from the store."""
        app = self._app
        if not app or app.latest_version <= 0:
            # Without store metadata, report the installed version (no update).
            return str(app.installed_version) if app else "unknown"
        return str(app.latest_version)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the app urn and runtime status."""
        app = self._app
        if not app:
            return {}
        return {"urn": app.urn, "status": app.status}

    async def async_install(
        self, version: str | None, backup: bool, **kwargs: Any
    ) -> None:
        """Install the pending app update."""
        try:
            await self.coordinator.async_install_app_update(self._urn)
        except RuntipiError as err:
            raise HomeAssistantError(
                f"Failed to update app {self._urn}: {err}"
            ) from err