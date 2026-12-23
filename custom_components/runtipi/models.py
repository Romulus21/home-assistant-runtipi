"""Data models for the Runtipi integration."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class RuntipiApp:
    """A single app installed on the Runtipi instance."""

    urn: str
    name: str
    status: str
    installed_version: int
    latest_version: int
    installed_docker_version: str | None = None
    latest_docker_version: str | None = None

    @property
    def has_newer_revision(self) -> bool:
        """Return True when the store has a newer revision than the one installed."""
        return self.installed_version < self.latest_version

    @property
    def update_available(self) -> bool:
        """Return True when an update is pending and not already being applied."""
        if self.status == "updating":
            return False
        return self.has_newer_revision

    @classmethod
    def from_api(cls, payload: dict[str, Any]) -> RuntipiApp:
        """Build an app from a ``/api/apps/installed`` entry."""
        app = payload.get("app") or {}
        info = payload.get("info") or {}
        metadata = payload.get("metadata") or {}

        urn = info.get("urn") or f"{app.get('appName', '')}:{app.get('appStoreSlug', '')}"
        return cls(
            urn=urn,
            name=info.get("name") or app.get("appName") or urn,
            status=app.get("status", "stopped"),
            installed_version=int(app.get("version") or 0),
            latest_version=int(metadata.get("latestVersion") or 0),
            installed_docker_version=_clean_version(info.get("version")),
            latest_docker_version=_clean_version(metadata.get("latestDockerVersion")),
        )

    @property
    def display_installed_version(self) -> str:
        """Human readable installed version (e.g. ``1.32.0``)."""
        return self.installed_docker_version or f"rev {self.installed_version}"

    @property
    def display_latest_version(self) -> str:
        """Human readable latest version.

        Identical to the installed one when there is no update, and always
        distinct from it when there is one, even if only the Runtipi revision
        changed (same Docker image tag, new app config). While the update is
        being applied, the target version is kept so it shows as in progress.
        """
        if not self.has_newer_revision:
            return self.display_installed_version
        latest = self.latest_docker_version or f"rev {self.latest_version}"
        if latest == self.display_installed_version:
            latest = f"{latest} (rev {self.latest_version})"
        return latest


def _clean_version(value: Any) -> str | None:
    """Return a usable Docker version string, or None when unknown."""
    if not value:
        return None
    text = str(value).strip()
    return None if text in ("", "0.0.0") else text


@dataclass(slots=True)
class RuntipiData:
    """Aggregated data fetched from a Runtipi instance on every refresh."""

    version: dict[str, Any] = field(default_factory=dict)
    apps: list[RuntipiApp] = field(default_factory=list)

    @property
    def current_version(self) -> str:
        """Installed Runtipi version."""
        return str(self.version.get("current") or "unknown")

    @property
    def latest_version(self) -> str:
        """Latest Runtipi version available upstream."""
        return str(self.version.get("latest") or self.current_version)

    @property
    def system_update_available(self) -> bool:
        """Return True if the instance can be upgraded to a newer release."""
        current = self.current_version
        latest = self.latest_version
        if not current or not latest or current == "unknown":
            return False
        return current.lstrip("v") != latest.lstrip("v")

    @property
    def apps_with_updates(self) -> list[RuntipiApp]:
        """Return the installed apps that have a newer version available."""
        return [app for app in self.apps if app.update_available]

    @property
    def apps_up_to_date(self) -> list[RuntipiApp]:
        """Return the installed apps that are already up to date."""
        return [app for app in self.apps if not app.update_available]