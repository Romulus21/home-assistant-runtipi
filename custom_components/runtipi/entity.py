"""Base entity for the Runtipi integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import RuntipiDataUpdateCoordinator
from .models import RuntipiData


class RuntipiEntity(CoordinatorEntity[RuntipiDataUpdateCoordinator]):
    """Common base class for all Runtipi entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: RuntipiDataUpdateCoordinator) -> None:
        super().__init__(coordinator)

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info for the Runtipi instance."""
        data = self.coordinator.data
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.client.base_url)},
            manufacturer="Runtipi",
            name="Runtipi",
            sw_version=data.current_version if data else None,
            configuration_url=self.coordinator.client.base_url,
        )