"""Constants for the Runtipi integration."""

from __future__ import annotations

from dataclasses import dataclass

DOMAIN = "runtipi"
PLATFORMS = ["binary_sensor", "sensor"]
NAME = "Runtipi"
MANUFACTURER = "Runtipi"

# Integration version, aligned with the Runtipi API generation this targets.
INTEGRATION_VERSION = "1.0.0"

# Config entry keys
CONF_URL = "url"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_TOTP = "totp_secret"

# Runtipi API endpoints (all prefixed with /api)
API_LOGIN = "/api/auth/login"
API_VERIFY_TOTP = "/api/auth/verify-totp"
API_USER_CONTEXT = "/api/user-context"
API_APPS_INSTALLED = "/api/apps/installed"
API_APP_LIFECYCLE_UPDATE = "/api/app-lifecycle/{urn}/update"

# Session cookie set by the Runtipi backend on successful login.
SESSION_COOKIE_NAME = "runtipi-sid"

# How often (seconds) to refresh data from the instance.
DEFAULT_SCAN_INTERVAL = 300