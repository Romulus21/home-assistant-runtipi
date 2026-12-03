# Runtipi for Home Assistant

A Home Assistant custom integration that connects to a [Runtipi](https://runtipi.io) instance and exposes whether the system and the installed apps have updates available.

> Communication-ready: you can drive Home Assistant automations/notifications (e.g. "a new Runtipi or app version is available") directly from the entities created by this integration.

## Features

- **System update binary sensor** – on when a newer Runtipi release is available.
- **App updates binary sensor** – on when at least one installed app has an update.
- **Per-app update binary sensors** – one `Update available` sensor per installed app, with the installed and latest version as attributes.
- **Sensors** – current version, latest version, number of installed apps, number of apps with updates.
- Session-based authentication with optional TOTP (two-factor) support.
- Automatic re-authentication when the Runtipi session expires.

## Installation

### HACS (recommended)

1. Open HACS → **Integrations**.
2. Click the three dots → **Custom repositories**.
3. Add this repository URL, category **Integration**.
4. Install **Runtipi** and restart Home Assistant.

### Manual

Copy the `custom_components/runtipi` folder into your Home Assistant `config/custom_components/` directory and restart.

## Configuration

The integration is configured from the Home Assistant UI:

1. Go to **Settings → Devices & services → Add integration**.
2. Search for **Runtipi**.
3. Fill in:
   - **URL** – base URL of your Runtipi dashboard, e.g. `https://tipi.example.com`.
   - **Username** / **Password** – your Runtipi credentials.
   - **TOTP secret** *(optional)* – Base32 secret, only if two-factor authentication is enabled.

## Entities

| Entity | Type | Description |
| --- | --- | --- |
| `update.<name>_system` | Update entity | Runtipi system version available upstream |
| `update.<name>_<app>` | Update entity | A specific installed app has a newer version (with an **Install** button) |
| `sensor.<name>_current_version` | Sensor | Installed Runtipi version |
| `sensor.<name>_latest_version` | Sensor | Latest Runtipi version upstream |
| `sensor.<name>_installed_apps` | Sensor | Number of installed apps |
| `sensor.<name>_apps_with_updates` | Sensor | Number of apps with pending updates |

> **Native updates panel** — the `update` entities appear automatically in Home Assistant's
> update panel (Settings → Updates, the sidebar badge and the dashboard), the same way
> firmware/add-on updates do. App updates can be triggered directly from the *Install*
> button.

## Example automation

Notify when a Runtipi or app update is available:

```yaml
alias: Runtipi updates available
trigger:
  - platform: state
    entity_id: update.runtipi_system
    attribute: latest_version
action:
  - service: notify.notify
    data:
      message: >-
        Runtipi update available!
        System: {{ states('update.runtipi_system') }} ({{ state_attr('update.runtipi_system', 'latest_version') }}),
        Apps to update: {{ state_attr('sensor.runtipi_apps_with_updates', 'apps') }}
```

## Notes

- The Runtipi API is polled every 5 minutes by default.
- Data is read-only: this integration reports update availability, it does not trigger updates by itself.

## License

MIT

## Credits

The Runtipi logo used in `icon.png`, `logo.png`, `dark_icon.png`, `logo_dark.png`
and the `brand/` directory is the property of the
[Runtipi](https://github.com/runtipi/runtipi) project and is reused here to
identify the integration. The horizontal wordmark (`logo.png` / `logo_dark.png`)
was composed locally from the official tipi icon.
