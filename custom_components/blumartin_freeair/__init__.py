"""The bluMartin freeAir integration."""

from __future__ import annotations

import logging

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr

from .const import (
    CONF_LOCAL,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SERIAL_NO,
    DEFAULT_PORT,
    DOMAIN,
)
from .coordinator import FreeAirConfigEntry, FreeAirCoordinator
from .freeair import FreeAirClient
from .server import DATA_SERVER, FreeAirServer

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
]


def _option(entry: FreeAirConfigEntry, key: str, default):
    return entry.options.get(key, entry.data.get(key, default))


async def async_setup_entry(hass: HomeAssistant, entry: FreeAirConfigEntry) -> bool:
    """Set up one freeAir unit."""
    local = _option(entry, CONF_LOCAL, False)
    client = FreeAirClient(
        entry.data[CONF_SERIAL_NO], entry.data[CONF_PASSWORD], local=local
    )
    coordinator = FreeAirCoordinator(hass, entry, client, local)

    if local:
        server: FreeAirServer | None = hass.data.get(DATA_SERVER)
        if server is None:
            server = FreeAirServer(hass, _option(entry, CONF_PORT, DEFAULT_PORT))
            try:
                await server.async_start()
            except OSError as err:
                raise ConfigEntryNotReady(
                    f"Cannot listen on port {server.port}: {err}"
                ) from err
            hass.data[DATA_SERVER] = server
        server.register(coordinator)
        # No first refresh: data arrives when the device pushes it.
    else:
        await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    @callback
    def _update_device_versions() -> None:
        """Keep firmware/board version in the device registry current."""
        data = coordinator.data
        if data is None:
            return
        registry = dr.async_get(hass)
        device = registry.async_get_device(identifiers={(DOMAIN, client.serial_no)})
        if device is None:
            return
        sw_version, hw_version = data.version, str(data.board_version)
        if device.sw_version != sw_version or device.hw_version != hw_version:
            registry.async_update_device(
                device.id, sw_version=sw_version, hw_version=hw_version
            )

    entry.async_on_unload(coordinator.async_add_listener(_update_device_versions))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: FreeAirConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: FreeAirConfigEntry) -> bool:
    """Unload one freeAir unit."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        server: FreeAirServer | None = hass.data.get(DATA_SERVER)
        if server is not None:
            server.unregister(entry.data[CONF_SERIAL_NO])
            if not server.has_units:
                await server.async_stop()
                hass.data.pop(DATA_SERVER)
    return unloaded
