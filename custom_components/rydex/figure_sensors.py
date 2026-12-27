"""Sensors for a vehicle's figures."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)

from .api import RydexFigures
from .coordinator import RydexConfigEntry, RydexCoordinator
from .entity import RydexVehicleEntity


@dataclass(frozen=True, kw_only=True)
class RydexFigureDescription(SensorEntityDescription):
    """Describes a figure sensor."""

    value_fn: Callable[[RydexFigures], float | None]


FIGURES: tuple[RydexFigureDescription, ...] = (
    RydexFigureDescription(
        key="running_cost_this_year",
        translation_key="running_cost_this_year",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="EUR",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda figures: figures.running_cost_this_year,
    ),
    RydexFigureDescription(
        key="cost_per_km_this_year",
        translation_key="cost_per_km_this_year",
        native_unit_of_measurement="EUR/km",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda figures: figures.cost_per_km_this_year,
    ),
    RydexFigureDescription(
        key="consumption",
        translation_key="consumption",
        native_unit_of_measurement="L/100 km",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda figures: figures.consumption,
    ),
    RydexFigureDescription(
        key="total_cost_of_ownership",
        translation_key="total_cost_of_ownership",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="EUR",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda figures: figures.total_cost_of_ownership,
    ),
)


def figure_sensors(
    coordinator: RydexCoordinator, entry: RydexConfigEntry, vehicle_id: str
) -> list[SensorEntity]:
    """The figure sensors of one vehicle."""
    return [
        RydexFigureSensor(coordinator, entry, vehicle_id, description)
        for description in FIGURES
    ]


class RydexFigureSensor(RydexVehicleEntity, SensorEntity):
    """One figure of a vehicle."""

    entity_description: RydexFigureDescription

    def __init__(
        self,
        coordinator: RydexCoordinator,
        entry: RydexConfigEntry,
        vehicle_id: str,
        description: RydexFigureDescription,
    ) -> None:
        super().__init__(coordinator, entry, vehicle_id, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        if self.vehicle is None:
            return None
        return self.entity_description.value_fn(self.vehicle.figures)
