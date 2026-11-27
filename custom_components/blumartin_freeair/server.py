"""Local HTTP server that receives telegrams pushed by freeAir units.

The device is told (via the FreeAir USB app) to send its data to this
Home Assistant instead of freeair-connect.de. It then calls
  GET /apps/data/blucontrol/?s=<id>&b=<base64 data>          (status telegram)
  GET /apps/data/blucontrol/control/?s=<id>                  (asks for settings)
where <id> contains the serial number and the firmware version.
"""

from __future__ import annotations

import base64
import binascii
import logging
from typing import TYPE_CHECKING

from aiohttp import web

from homeassistant.core import HomeAssistant

from .const import DOMAIN

if TYPE_CHECKING:
    from .coordinator import FreeAirCoordinator

_LOGGER = logging.getLogger(__name__)

DATA_SERVER = f"{DOMAIN}_server"


def _parse_id(s_value: str) -> tuple[str, str]:
    """Return (serial number, firmware version) from the device's id string."""
    serial_part, version = s_value.split("y", 1)
    serial_no = serial_part.split("x")[2]
    return serial_no, version


class FreeAirServer:
    """One server shared by all freeAir units in local mode."""

    def __init__(self, hass: HomeAssistant, port: int) -> None:
        self._hass = hass
        self.port = port
        self._runner: web.AppRunner | None = None
        self._units: dict[str, FreeAirCoordinator] = {}

    async def async_start(self) -> None:
        app = web.Application()
        app.add_routes(
            [
                web.get("/apps/data/blucontrol/", self._handle_data),
                web.get("/apps/data/blucontrol/control/", self._handle_control),
            ]
        )
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        site = web.TCPSite(runner, port=self.port)
        try:
            await site.start()
        except OSError:
            await runner.cleanup()
            raise
        self._runner = runner
        _LOGGER.info("freeAir server listening on port %s", self.port)

    async def async_stop(self) -> None:
        if self._runner:
            await self._runner.cleanup()
            self._runner = None
            _LOGGER.info("freeAir server stopped")

    def register(self, coordinator: FreeAirCoordinator) -> None:
        self._units[coordinator.client.serial_no] = coordinator

    def unregister(self, serial_no: str) -> None:
        self._units.pop(serial_no, None)

    @property
    def has_units(self) -> bool:
        return bool(self._units)

    def _find(self, request: web.Request) -> tuple[FreeAirCoordinator | None, str]:
        s_value = request.rel_url.query.get("s", "")
        try:
            serial_no, version = _parse_id(s_value)
        except (ValueError, IndexError):
            _LOGGER.warning("Ignoring request with unexpected id %r", s_value)
            return None, ""
        unit = self._units.get(serial_no)
        if unit is None:
            _LOGGER.warning(
                "Data from freeAir %s received, but this unit is not set up "
                "in local mode",
                serial_no,
            )
        return unit, version

    async def _handle_data(self, request: web.Request) -> web.Response:
        unit, version = self._find(request)
        b_value = request.rel_url.query.get("b")
        if unit is None or not b_value:
            return web.Response()
        try:
            # The device uses ';' as base64 padding instead of '='
            encrypted = base64.b64decode(b_value.replace(";", "="), altchars=b"-_")
            await unit.async_handle_push(encrypted, version)
        except (binascii.Error, ValueError, IndexError) as err:
            _LOGGER.warning(
                "Could not decode data from freeAir %s: %s", unit.client.serial_no, err
            )
        return web.Response()

    async def _handle_control(self, request: web.Request) -> web.Response:
        unit, _ = self._find(request)
        comfort_level = 5
        operation_mode = 1
        if unit is not None:
            comfort_level = unit.client.comfort_level or comfort_level
            operation_mode = unit.client.operation_mode or operation_mode
        return web.Response(text=f"heart__beat11{comfort_level}{operation_mode}\n")
