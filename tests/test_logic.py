"""Standalone tests for the Runtipi integration logic (no Home Assistant needed).

Run with:  python3 tests/test_logic.py
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components" / "runtipi"
sys.path.insert(0, str(PKG.parent.parent))


def _load(mod_name: str, filename: str):
    """Load a module by file path without running the package __init__."""
    spec = importlib.util.spec_from_file_location(mod_name, PKG / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = module
    spec.loader.exec_module(module)
    return module


# Register the package name so relative imports in api.py resolve.
import types  # noqa: E402

_pkg = types.ModuleType("runtipi_pkg")
_pkg.__path__ = [str(PKG)]
sys.modules["runtipi_pkg"] = _pkg

const_mod = _load("runtipi_pkg.const", "const.py")
models_mod = _load("runtipi_pkg.models", "models.py")
api_mod = _load("runtipi_pkg.api", "api.py")

RuntipiApp = models_mod.RuntipiApp
RuntipiData = models_mod.RuntipiData
RuntipiApiClient = api_mod.RuntipiApiClient
RuntipiAuthError = api_mod.RuntipiAuthError


class MockRuntipi(BaseHTTPRequestHandler):
    """A tiny in-memory Runtipi API used by the tests."""

    def log_message(self, *args):  # silence
        return

    def _send(self, code: int, body, cookies: dict | None = None):
        payload = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        if cookies:
            for value in cookies.values():
                self.send_header("Set-Cookie", value)
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(length) or b"{}")
        if self.path == "/api/auth/login":
            if data.get("username") == "admin" and data.get("password") == "secret":
                if data.get("username") == "totp-user":
                    self._send(200, {"success": True, "totpSessionId": "tsid"})
                else:
                    self._send(200, {"success": True}, {"sid": "runtipi-sid=abc123; Path=/"})
            elif data.get("username") == "totp-user" and data.get("password") == "secret":
                self._send(200, {"success": True, "totpSessionId": "tsid"})
            else:
                self._send(401, {"message": "Invalid credentials"})
        elif self.path == "/api/auth/verify-totp":
            if data.get("totpSessionId") == "tsid" and len(data.get("totpCode", "")) == 6:
                self._send(200, {"success": True}, {"sid": "runtipi-sid=abc123; Path=/"})
            else:
                self._send(401, {"message": "Invalid TOTP"})
        else:
            self._send(404, {"message": "not found"})

    def do_PATCH(self):  # noqa: N802
        # Mirror Runtipi's AuthGuard origin check for session-authenticated writes.
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        if origin != f"http://{host}":
            self._send(403, {"message": "Invalid request origin."})
            return
        self._send(200, {"success": True})

    def do_GET(self):  # noqa: N802
        cookie = self.headers.get("Cookie", "")
        if "runtipi-sid=abc123" not in cookie:
            self._send(401, {"message": "Unauthorized"})
            return
        if self.path == "/api/user-context":
            self._send(
                200,
                {"version": {"current": "4.0.0", "latest": "4.1.0", "body": ""}},
            )
        elif self.path == "/api/apps/installed":
            self._send(
                200,
                {
                    "installed": [
                        {
                            "app": {"version": 3, "status": "running"},
                            "info": {"urn": "jellyfin:tipi", "name": "Jellyfin"},
                            "metadata": {"latestVersion": 4},
                        },
                        {
                            "app": {"version": 2, "status": "running"},
                            "info": {"urn": "nextcloud:tipi", "name": "Nextcloud"},
                            "metadata": {"latestVersion": 2},
                        },
                    ]
                },
            )
        else:
            self._send(404, {"message": "not found"})


def test_models():
    data = RuntipiData(
        version={"current": "4.0.0", "latest": "4.1.0"},
        apps=[
            RuntipiApp.from_api(
                {
                    "app": {"version": 3, "status": "running"},
                    "info": {"urn": "jellyfin:tipi", "name": "Jellyfin", "version": "10.9.0"},
                    "metadata": {"latestVersion": 4, "latestDockerVersion": "10.10.0"},
                }
            ),
            RuntipiApp.from_api(
                {
                    "app": {"version": 2, "status": "running"},
                    "info": {"urn": "nextcloud:tipi", "name": "Nextcloud"},
                    "metadata": {"latestVersion": 2},
                }
            ),
        ],
    )
    assert data.system_update_available is True
    assert data.current_version == "4.0.0"
    assert data.latest_version == "4.1.0"
    assert len(data.apps_with_updates) == 1
    assert data.apps_with_updates[0].name == "Jellyfin"
    assert len(data.apps_up_to_date) == 1

    # An app whose store metadata is unknown (latestVersion 0) has no update,
    # mirroring the UpdateEntity's latest_version fallback to installed.
    unknown = RuntipiApp.from_api(
        {
            "app": {"version": 5, "status": "running"},
            "info": {"urn": "foo:tipi", "name": "Foo"},
            "metadata": {},
        }
    )
    jelly = data.apps_with_updates[0]
    assert jelly.display_installed_version == "10.9.0"
    assert jelly.display_latest_version == "10.10.0"
    nextcloud = data.apps_up_to_date[0]
    assert nextcloud.display_installed_version == nextcloud.display_latest_version
    # Same Docker tag, new Runtipi revision: still shown as distinct versions.
    rev_only = RuntipiApp.from_api(
        {
            "app": {"version": 60, "status": "running"},
            "info": {"urn": "vaultwarden:migrated", "name": "VaultWarden", "version": "1.32.0"},
            "metadata": {"latestVersion": 62, "latestDockerVersion": "1.32.0"},
        }
    )
    assert rev_only.display_installed_version == "1.32.0"
    assert rev_only.display_latest_version == "1.32.0 (rev 62)"
    # While updating: not counted as pending, but the target version is kept.
    updating = RuntipiApp.from_api(
        {
            "app": {"version": 256, "status": "updating"},
            "info": {"urn": "immich:migrated", "name": "Immich", "version": "v3.4.3"},
            "metadata": {"latestVersion": 258, "latestDockerVersion": "v3.4.4"},
        }
    )
    assert updating.update_available is False
    assert updating.has_newer_revision is True
    assert updating.display_latest_version == "v3.4.4"

    assert unknown.latest_version == 0
    assert unknown.update_available is False
    # System with no upstream difference reports no update.
    same = RuntipiData(version={"current": "4.1.0", "latest": "4.1.0"}, apps=[])
    assert same.system_update_available is False
    print("test_models OK")


async def test_api_client():
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockRuntipi)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    import aiohttp  # imported here so the models test runs even without it

    try:
        async with aiohttp.ClientSession() as session:
            bad = RuntipiApiClient(
                session=session,
                base_url=f"http://127.0.0.1:{port}",
                username="admin",
                password="wrong",
            )
            try:
                await bad.async_validate()
                raise AssertionError("expected RuntipiAuthError")
            except RuntipiAuthError:
                pass

        async with aiohttp.ClientSession() as session:
            client = RuntipiApiClient(
                session=session,
                base_url=f"http://127.0.0.1:{port}",
                username="admin",
                password="secret",
            )
            context = await client.async_validate()
            assert context["version"]["latest"] == "4.1.0"
            apps = await client.async_get_installed_apps()
            assert len(apps) == 2
            # Writes must carry a matching Origin header (Runtipi CSRF guard).
            await client.async_update_app("jellyfin:tipi")

            # Simulate an expired session: clear the internal cookie and ensure
            # the client transparently re-authenticates on the next request.
            client._cookies = {}
            context = await client.async_validate()
            assert context["version"]["current"] == "4.0.0"
        print("test_api_client OK")

        # TOTP flow: login returns a totpSessionId, then verify-totp sets the cookie.
        async with aiohttp.ClientSession() as session:
            totp_client = RuntipiApiClient(
                session=session,
                base_url=f"http://127.0.0.1:{port}",
                username="totp-user",
                password="secret",
                totp_secret="JBSWY3DPEHPK3PXP",
            )
            context = await totp_client.async_validate()
            assert context["version"]["latest"] == "4.1.0"
        print("test_totp OK")
    finally:
        server.shutdown()


if __name__ == "__main__":
    test_models()
    asyncio.run(test_api_client())
    print("ALL TESTS PASSED")