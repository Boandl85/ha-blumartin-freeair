"""Data coordinator for one freeAir unit."""

from __future__ import annotations

from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import CLOUD_SCAN_INTERVAL, DOMAIN, LOCAL_CHECK_INTERVAL, LOCAL_STALE_AFTER
from .freeair import Data, FreeAirAuthError, FreeAirClient, FreeAirError

_LOGGER = logging.getLogger(__name__)

type FreeAirConfigEntry = ConfigEntry[FreeAirCoordinator]


class FreeAirCoordinator(DataUpdateCoordinator[Data]):
    """Keeps the newest telegram of one unit.

    Cloud mode polls freeair-connect.de. Local mode receives telegrams pushed
    by the device and only checks periodically that they keep coming.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: FreeAirClient,
        local: bool,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {client.serial_no}",
            update_interval=LOCAL_CHECK_INTERVAL if local else CLOUD_SCAN_INTERVAL,
        )
        self.client = client
        self.local = local
        self.last_push: datetime | None = None

    async def _async_update_data(self) -> Data:
        if self.local:
            return self._check_local()
        try:
            return await self.hass.async_add_executor_job(self.client.fetch)
        except FreeAirAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except FreeAirError as err:
            raise UpdateFailed(str(err)) from err

    def _check_local(self) -> Data:
        if self.client.data is None or self.last_push is None:
            raise UpdateFailed(
                "No data received from the device yet. Is the server address set "
                "to this Home Assistant in the FreeAir USB app?"
            )
        if dt_util.utcnow() - self.last_push > LOCAL_STALE_AFTER:
            raise UpdateFailed(
                f"No data received from the device since {self.last_push.isoformat()}"
            )
        return self.client.data

    async def async_handle_push(
        self, encrypted: bytes, version: str
    ) -> None:
        """Process a telegram pushed by the device (local mode)."""
        now = dt_util.now()
        data = self.client.parse_local(encrypted, now.replace(tzinfo=None), version)
        self.last_push = dt_util.utcnow()
        if data.has_error:
            await self.hass.async_add_executor_job(self.client.update_error_text)
        else:
            self.client.error_text = {}
        self.async_set_updated_data(data)

    async def async_set_comfort_level(self, value: int) -> None:
        await self._async_send(self.client.set_comfort_level, value)

    async def async_set_operation_mode(self, value: int) -> None:
        await self._async_send(self.client.set_operation_mode, value)

    async def _async_send(self, func, value: int) -> None:
        try:
            await self.hass.async_add_executor_job(func, value)
        except FreeAirError as err:
            raise HomeAssistantError(str(err)) from err
        # Show the new value right away (marked as assumed until confirmed).
        self.async_update_listeners()
