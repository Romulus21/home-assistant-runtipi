"""Config flow for the Runtipi integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    RuntipiApiClient,
    RuntipiAuthError,
    RuntipiConnectionError,
)
from .const import (
    CONF_PASSWORD,
    CONF_TOTP,
    CONF_URL,
    CONF_USERNAME,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): str,
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): str,
        vol.Optional(CONF_TOTP): str,
    }
)


class RuntipiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow for Runtipi."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            url = user_input[CONF_URL].strip().rstrip("/")
            if not url.startswith(("http://", "https://")):
                url = f"https://{url}"

            client = RuntipiApiClient(
                session=async_get_clientsession(self.hass),
                base_url=url,
                username=user_input[CONF_USERNAME],
                password=user_input[CONF_PASSWORD],
                totp_secret=user_input.get(CONF_TOTP) or None,
            )

            try:
                await client.async_validate()
            except RuntipiAuthError:
                errors["base"] = "invalid_auth"
            except RuntipiConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected exception during Runtipi setup")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(url)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=url,
                    data={
                        CONF_URL: url,
                        CONF_USERNAME: user_input[CONF_USERNAME],
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        CONF_TOTP: user_input.get(CONF_TOTP) or "",
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input or {}
            ),
            errors=errors,
        )