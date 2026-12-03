"""Data update coordinator for the Runtipi integration."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import RuntipiApiClient, RuntipiAuthError, RuntipiConnectionError
from .const import DOMAIN
from .models import RuntipiApp, RuntipiData

_LOGGER = logging.getLogger(__name__)


class RuntipiDataUpdateCoordinator(DataUpdateCoordinator[RuntipiData]):
    """Fetch the system version and installed apps from a Runtipi instance."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: RuntipiApiClient,
        update_interval: timedelta,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {entry.title}",
            update_interval=update_interval,
            config_entry=entry,
        )
        self.client = client

    async def _async_update_data(self) -> RuntipiData:
        """Fetch and aggregate data from the Runtipi instance."""
        try:
            context = await self.client.async_get_user_context()
            raw_apps = await self.client.async_get_installed_apps()
        except RuntipiAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except RuntipiConnectionError as err:
            raise UpdateFailed(str(err)) from err

        version = context.get("version") or {}
        apps = [RuntipiApp.from_api(item) for item in raw_apps]
        return RuntipiData(version=version, apps=apps)

    async def async_install_app_update(self, urn: str) -> None:
        """Trigger an update for a single app and refresh the data."""
        await self.client.async_update_app(urn)
        await self.async_request_refresh()