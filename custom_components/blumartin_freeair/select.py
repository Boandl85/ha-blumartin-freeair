"""Operation mode of a freeAir unit."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import SELECTABLE_MODES
from .coordinator import FreeAirConfigEntry
from .entity import FreeAirEntity

OPERATION_MODE = SelectEntityDescription(
    key="operation_mode_select",
    translation_key="operation_mode_select",
    options=list(SELECTABLE_MODES),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([FreeAirOperationMode(entry.runtime_data, OPERATION_MODE)])


class FreeAirOperationMode(FreeAirEntity, SelectEntity):
    """Comfort / Sleep / Turbo / Turbo-Cool."""

    @property
    def current_option(self) -> str | None:
        data = self.coordinator.data
        if not data:
            return None
        mode = data.operation_mode_str
        # Service/test modes cannot be selected; show nothing selected then.
        return mode if mode in SELECTABLE_MODES else None

    @property
    def assumed_state(self) -> bool:
        data = self.coordinator.data
        return bool(data and data.is_operation_mode_assumed)

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_operation_mode(SELECTABLE_MODES[option])
