"""Sensors for Rydex."""

from __future__ import annotations

from collections.abc import Iterable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import RydexConfigEntry, RydexCoordinator
from .entity import RydexVehicleEntity, async_add_vehicle_entities
from .figure_sensors import figure_sensors
from .reminder_sensors import RydexDueListSensor, reminder_sensors

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RydexConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the due list sensor and each vehicle's sensors."""
    coordinator = entry.runtime_data

    def _create(vehicle_id: str) -> Iterable[SensorEntity]:
        yield RydexOdometerSensor(coordinator, entry, vehicle_id)
        yield from figure_sensors(coordinator, entry, vehicle_id)
        yield from reminder_sensors(coordinator, entry, vehicle_id)

    async_add_entities([RydexDueListSensor(coordinator, entry)])
    async_add_vehicle_entities(entry, async_add_entities, _create)


class RydexOdometerSensor(RydexVehicleEntity, SensorEntity):
    """Odometer reading of a vehicle."""

    _attr_translation_key = "odometer"
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS

    def __init__(
        self, coordinator: RydexCoordinator, entry: RydexConfigEntry, vehicle_id: str
    ) -> None:
        super().__init__(coordinator, entry, vehicle_id, "odometer")

    @property
    def native_value(self) -> int | None:
        return self.vehicle.current_odometer if self.vehicle else None
