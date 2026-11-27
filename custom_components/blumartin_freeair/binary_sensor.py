"""Binary sensors of a freeAir unit."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import FreeAirConfigEntry
from .entity import FreeAirEntity

BINARY_SENSORS: tuple[BinarySensorEntityDescription, ...] = (
    BinarySensorEntityDescription(
        key="filter_supply_full",
        translation_key="filter_supply_full",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    BinarySensorEntityDescription(
        key="filter_extract_full",
        translation_key="filter_extract_full",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    BinarySensorEntityDescription(
        key="has_error",
        translation_key="has_error",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    BinarySensorEntityDescription(
        key="summer_cooling",
        translation_key="summer_cooling",
    ),
    BinarySensorEntityDescription(
        key="humidity_reduction_mode",
        translation_key="humidity_reduction_mode",
    ),
    BinarySensorEntityDescription(
        key="deicing",
        translation_key="deicing",
    ),
    BinarySensorEntityDescription(
        key="fan_lim_2nd_room",
        translation_key="fan_lim_2nd_room",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BinarySensorEntityDescription(
        key="b_2nd_room_only_20",
        translation_key="b_2nd_room_only_20",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        FreeAirBinarySensor(coordinator, description) for description in BINARY_SENSORS
    )


class FreeAirBinarySensor(FreeAirEntity, BinarySensorEntity):
    """An on/off state of the unit."""

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        return getattr(data, self.entity_description.key) if data else None
