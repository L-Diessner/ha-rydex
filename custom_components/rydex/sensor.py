"""Sensors for Rydex."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import RydexVehicle
from .const import DOMAIN
from .coordinator import RydexConfigEntry, RydexCoordinator

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RydexConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up odometer sensors, adding new vehicles as they appear."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def _add_new_vehicles() -> None:
        current = set(coordinator.data.vehicles)
        known.intersection_update(current)
        new_ids = current - known
        if not new_ids:
            return
        known.update(new_ids)
        async_add_entities(
            RydexOdometerSensor(coordinator, entry, vehicle_id) for vehicle_id in new_ids
        )

    _add_new_vehicles()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_vehicles))


class RydexOdometerSensor(CoordinatorEntity[RydexCoordinator], SensorEntity):
    """Odometer reading of a vehicle."""

    _attr_has_entity_name = True
    _attr_translation_key = "odometer"
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS

    def __init__(
        self, coordinator: RydexCoordinator, entry: RydexConfigEntry, vehicle_id: str
    ) -> None:
        super().__init__(coordinator)
        self._vehicle_id = vehicle_id
        vehicle = coordinator.data.vehicles[vehicle_id]
        self._attr_unique_id = f"{entry.entry_id}_{vehicle_id}_odometer"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_{vehicle_id}")},
            name=vehicle.name,
            manufacturer="Rydex",
            model=vehicle.kind,
        )

    @property
    def _vehicle(self) -> RydexVehicle | None:
        return self.coordinator.data.vehicles.get(self._vehicle_id)

    @property
    def available(self) -> bool:
        return super().available and self._vehicle is not None

    @property
    def native_value(self) -> int | None:
        vehicle = self._vehicle
        return vehicle.current_odometer if vehicle else None
