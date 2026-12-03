"""Setup for the Runtipi integration."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import RuntipiApiClient, RuntipiAuthError, RuntipiConnectionError
from .const import (
    CONF_PASSWORD,
    CONF_TOTP,
    CONF_URL,
    CONF_USERNAME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    PLATFORMS,
)
from .coordinator import RuntipiDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

type RuntipiConfigEntry = ConfigEntry[RuntipiDataUpdateCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: RuntipiConfigEntry) -> bool:
    """Set up Runtipi from a config entry."""
    client = RuntipiApiClient(
        session=async_get_clientsession(hass),
        base_url=entry.data[CONF_URL],
        username=entry.data[CONF_USERNAME],
        password=entry.data[CONF_PASSWORD],
        totp_secret=entry.data.get(CONF_TOTP) or None,
    )

    coordinator = RuntipiDataUpdateCoordinator(
        hass, entry, client, timedelta(seconds=DEFAULT_SCAN_INTERVAL)
    )
    try:
        await coordinator.async_config_entry_first_refresh()
    except ConfigEntryAuthFailed:
        raise
    except RuntipiAuthError as err:  # pragma: no cover - defensive
        raise ConfigEntryAuthFailed(str(err)) from err
    except RuntipiConnectionError as err:
        raise ConfigEntryNotReady(str(err)) from err
    except Exception as err:  # noqa: BLE001
        raise ConfigEntryNotReady(f"Error communicating with Runtipi: {err}") from err

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: RuntipiConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)