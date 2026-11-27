"""Sensors of a freeAir unit."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import FreeAirConfigEntry
from .entity import FreeAirEntity
from .freeair import CONTROL_AUTO_MODES, OPERATION_MODES, Data

try:  # Home Assistant 2026.x and later
    from homeassistant.const import UnitOfRatio

    PPM = UnitOfRatio.PARTS_PER_MILLION
except ImportError:  # older releases
    from homeassistant.const import CONCENTRATION_PARTS_PER_MILLION as PPM


def _local_time(value: datetime) -> datetime:
    """Device and cloud report naive local times."""
    return value.replace(tzinfo=dt_util.get_default_time_zone())


@dataclass(frozen=True, kw_only=True)
class FreeAirSensorDescription(SensorEntityDescription):
    """Describes one sensor and how to read it from a telegram."""

    value_fn: Callable[[Data], Any]


def _temperature(key: str) -> FreeAirSensorDescription:
    return FreeAirSensorDescription(
        key=key,
        translation_key=key,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda d: getattr(d, key),
    )


def _filter_status(key: str) -> FreeAirSensorDescription:
    return FreeAirSensorDescription(
        key=key,
        translation_key=key,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: getattr(d, key),
    )


SENSORS: tuple[FreeAirSensorDescription, ...] = (
    _temperature("temp_outdoor"),
    _temperature("temp_supply"),
    _temperature("temp_extract"),
    _temperature("temp_exhaust"),
    _temperature("temp_virt_sup_exit"),
    FreeAirSensorDescription(
        key="humidity_outdoor_rel",
        translation_key="humidity_outdoor_rel",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.humidity_outdoor_rel,
    ),
    FreeAirSensorDescription(
        key="humidity_extract_rel",
        translation_key="humidity_extract_rel",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.humidity_extract_rel,
    ),
    FreeAirSensorDescription(
        key="co2_extract",
        translation_key="co2_extract",
        native_unit_of_measurement=PPM,
        device_class=SensorDeviceClass.CO2,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.co2_extract,
    ),
    FreeAirSensorDescription(
        key="air_pressure",
        translation_key="air_pressure",
        native_unit_of_measurement=UnitOfPressure.HPA,
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.air_pressure,
    ),
    FreeAirSensorDescription(
        key="air_flow",
        translation_key="air_flow",
        native_unit_of_measurement=UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.air_flow,
    ),
    FreeAirSensorDescription(
        key="air_flow_avg",
        translation_key="air_flow_avg",
        native_unit_of_measurement=UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.air_flow_avg,
    ),
    FreeAirSensorDescription(
        key="fan_speed",
        translation_key="fan_speed",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.fan_speed,
    ),
    FreeAirSensorDescription(
        key="fan_speed_supply",
        translation_key="fan_speed_supply",
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.fan_speed_supply,
    ),
    FreeAirSensorDescription(
        key="fan_speed_extract",
        translation_key="fan_speed_extract",
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.fan_speed_extract,
    ),
    FreeAirSensorDescription(
        key="heat_recovery",
        translation_key="heat_recovery",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.heat_recovery,
    ),
    FreeAirSensorDescription(
        key="energy_savings",
        translation_key="energy_savings",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.energy_savings,
    ),
    FreeAirSensorDescription(
        key="operation_mode",
        translation_key="operation_mode",
        device_class=SensorDeviceClass.ENUM,
        options=sorted(set(OPERATION_MODES.values())),
        value_fn=lambda d: d.operation_mode_str,
    ),
    FreeAirSensorDescription(
        key="control_auto",
        translation_key="control_auto",
        device_class=SensorDeviceClass.ENUM,
        options=list(CONTROL_AUTO_MODES.values()),
        value_fn=lambda d: d.control_auto_str,
    ),
    _filter_status("filter_status_supply"),
    _filter_status("filter_status_extract"),
    FreeAirSensorDescription(
        key="filter_hours",
        translation_key="filter_hours",
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.filter_hours,
    ),
    FreeAirSensorDescription(
        key="operating_hours",
        translation_key="operating_hours",
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.operating_hours,
    ),
    FreeAirSensorDescription(
        key="rssi",
        translation_key="rssi",
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d.rssi,
    ),
    FreeAirSensorDescription(
        key="last_update",
        translation_key="last_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: _local_time(d.timestamp),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FreeAirConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        FreeAirSensor(coordinator, description) for description in SENSORS
    ]
    entities.append(FreeAirErrorSensor(coordinator))
    async_add_entities(entities)


class FreeAirSensor(FreeAirEntity, SensorEntity):
    """A measured or derived value."""

    entity_description: FreeAirSensorDescription

    @property
    def native_value(self) -> Any:
        data = self.coordinator.data
        return self.entity_description.value_fn(data) if data else None


class FreeAirErrorSensor(FreeAirEntity, SensorEntity):
    """Error code of the unit, with the explanation from the cloud."""

    def __init__(self, coordinator) -> None:
        super().__init__(
            coordinator,
            SensorEntityDescription(
                key="error_state",
                translation_key="error_state",
                entity_category=EntityCategory.DIAGNOSTIC,
            ),
        )

    @property
    def native_value(self) -> int | None:
        data = self.coordinator.data
        return data.error_state if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        texts = self.coordinator.client.error_text
        language = self.hass.config.language if self.hass else "en"
        return {"error_text": texts.get(language) or texts.get("en")}
