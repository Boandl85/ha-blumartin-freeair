"""Diagnostics for bluMartin freeAir."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_PASSWORD
from .coordinator import FreeAirConfigEntry

TO_REDACT = {CONF_PASSWORD}

_FIELDS = (
    "version",
    "version_fa100",
    "board_version",
    "timestamp",
    "operation_mode",
    "comfort_level",
    "control_auto",
    "error_state",
    "fan_speed",
    "air_flow",
    "temp_outdoor",
    "temp_supply",
    "temp_extract",
    "temp_exhaust",
    "co2_extract",
    "rssi",
    "filter_status_supply",
    "filter_status_extract",
)


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: FreeAirConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    data = coordinator.data
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        },
        "local": coordinator.local,
        "last_update_success": coordinator.last_update_success,
        "last_push": coordinator.last_push.isoformat() if coordinator.last_push else None,
        "error_text": coordinator.client.error_text,
        "data": {key: str(getattr(data, key)) for key in _FIELDS} if data else None,
    }
