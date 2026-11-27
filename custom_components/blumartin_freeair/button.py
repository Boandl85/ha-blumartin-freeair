"""Refresh button of a freeAir unit (cloud mode)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import FreeAirConfigEntry
from .entity import FreeAirEntity

REFRESH = ButtonEntityDescription(
    key="refresh",
    translation_key="refresh",
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    if not coordinator.local:
        # In local mode the device pushes on its own; nothing to fetch.
        async_add_entities([FreeAirRefreshButton(coordinator, REFRESH)])


class FreeAirRefreshButton(FreeAirEntity, ButtonEntity):
    """Fetch the newest data from the cloud now."""

    @property
    def available(self) -> bool:
        # Must stay pressable even when the last fetch failed.
        return True

    async def async_press(self) -> None:
        await self.coordinator.async_request_refresh()
