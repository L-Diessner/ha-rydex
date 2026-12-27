"""Shared entity code for Rydex."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import RydexVehicle
from .const import DOMAIN
from .coordinator import RydexConfigEntry, RydexCoordinator


class RydexVehicleEntity(CoordinatorEntity[RydexCoordinator]):
    """An entity on a vehicle's device."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: RydexCoordinator,
        entry: RydexConfigEntry,
        vehicle_id: str,
        key: str,
    ) -> None:
        super().__init__(coordinator)
        self._vehicle_id = vehicle_id
        vehicle = coordinator.data.vehicles[vehicle_id]
        self._attr_unique_id = f"{entry.entry_id}_{vehicle_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_{vehicle_id}")},
            name=vehicle.name,
            manufacturer="Rydex",
            model=vehicle.kind,
        )

    @property
    def vehicle(self) -> RydexVehicle | None:
        """The vehicle, or None once it is gone from Rydex."""
        return self.coordinator.data.vehicles.get(self._vehicle_id)

    @property
    def available(self) -> bool:
        return super().available and self.vehicle is not None


@callback
def async_add_vehicle_entities(
    entry: RydexConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    create: Callable[[str], Iterable[Entity]],
) -> None:
    """Add the entities of each vehicle, now and whenever one appears."""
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
            entity for vehicle_id in new_ids for entity in create(vehicle_id)
        )

    _add_new_vehicles()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_vehicles))
