"""Base entity for freeAir units."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import FreeAirCoordinator


class FreeAirEntity(CoordinatorEntity[FreeAirCoordinator]):
    """An entity of one freeAir unit."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: FreeAirCoordinator, description: EntityDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        serial_no = coordinator.client.serial_no
        self._attr_unique_id = f"{serial_no}_{description.key}"
        data = coordinator.data
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial_no)},
            name=f"freeAir {serial_no}",
            manufacturer=MANUFACTURER,
            model=MODEL,
            serial_number=serial_no,
            sw_version=data.version if data else None,
            hw_version=str(data.board_version) if data else None,
            configuration_url=(
                None
                if coordinator.local
                else f"https://freeair-connect.de/?serialnumber={serial_no}"
            ),
        )

    @property
    def available(self) -> bool:
        """Unavailable until the first telegram arrived (local mode)."""
        return super().available and self.coordinator.data is not None
