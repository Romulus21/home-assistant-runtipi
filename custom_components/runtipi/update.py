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
from homeassistant.helpers.device_registry import DeviceInfo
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
    """Update entity for a single installed app, with an install button.

    Each app gets its own device (linked to the Runtipi hub) because Home
    Assistant's Updates panel titles each row with the device name: with a
    single shared device, every row would just read "Runtipi".
    """

    _attr_device_class = UpdateDeviceClass.FIRMWARE
    # PROGRESS is required for Home Assistant to read our in_progress value;
    # without it, HA only reports progress for installs it started itself.
    _attr_supported_features = (
        UpdateEntityFeature.INSTALL | UpdateEntityFeature.PROGRESS
    )
    _attr_name = None  # use the app device name

    def __init__(self, coordinator: RuntipiDataUpdateCoordinator, urn: str) -> None:
        super().__init__(coordinator)
        self._urn = urn
        self._attr_unique_id = f"{coordinator.client.base_url}_app_{urn}_update"
        app = self._app
        self._app_name = app.name if app else urn

    @property
    def device_info(self) -> DeviceInfo:
        """Return a dedicated device for this app, attached to the hub."""
        base_url = self.coordinator.client.base_url
        app = self._app
        return DeviceInfo(
            identifiers={(DOMAIN, f"{base_url}_app_{self._urn}")},
            manufacturer="Runtipi",
            model="Runtipi app",
            name=self._app_name,
            sw_version=app.display_installed_version if app else None,
            via_device=(DOMAIN, base_url),
            configuration_url=base_url,
        )

    @property
    def _app(self) -> RuntipiApp | None:
        for app in self.coordinator.data.apps:
            if app.urn == self._urn:
                return app
        return None

    @property
    def available(self) -> bool:
        """Return True while the app is still installed."""
        return super().available and self._app is not None

    @property
    def installed_version(self) -> str | None:
        """Return the installed app version (Docker tag, e.g. 1.32.0)."""
        app = self._app
        return app.display_installed_version if app else None

    @property
    def latest_version(self) -> str | None:
        """Return the latest app version from the store."""
        app = self._app
        return app.display_latest_version if app else None

    @property
    def in_progress(self) -> bool:
        """Return True while Runtipi is updating the app."""
        app = self._app
        return bool(app and app.status == "updating")

    def version_is_newer(self, latest_version: str, installed_version: str) -> bool:
        """Decide from the Runtipi revision, not the free-form Docker tag."""
        app = self._app
        return bool(app and app.has_newer_revision)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the app urn, runtime status and Runtipi revisions."""
        app = self._app
        if not app:
            return {}
        return {
            "urn": app.urn,
            "status": app.status,
            "installed_revision": app.installed_version,
            "latest_revision": app.latest_version,
        }

    async def async_install(
        self, version: str | None, backup: bool, **kwargs: Any
    ) -> None:
        """Install the pending app update."""
        try:
            await self.coordinator.async_install_app_update(self._urn)
        except RuntipiError as err:
            raise HomeAssistantError(
                f"Failed to update {self._app_name}: {err}"
            ) from err
