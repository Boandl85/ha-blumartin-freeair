"""Comfort level (fan stage) of a freeAir unit."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import FreeAirConfigEntry
from .entity import FreeAirEntity

COMFORT_LEVEL = NumberEntityDescription(
    key="comfort_level",
    translation_key="comfort_level",
    native_min_value=1,
    native_max_value=5,
    native_step=1,
    mode=NumberMode.SLIDER,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([FreeAirComfortLevel(entry.runtime_data, COMFORT_LEVEL)])


class FreeAirComfortLevel(FreeAirEntity, NumberEntity):
    """Comfort level 1-5."""

    @property
    def native_value(self) -> int | None:
        data = self.coordinator.data
        return data.comfort_level if data else None

    @property
    def assumed_state(self) -> bool:
        data = self.coordinator.data
        return bool(data and data.is_comfort_level_assumed)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_comfort_level(int(value))
