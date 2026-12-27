"""Tests for the Rydex figure sensors."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.rydex.const import DOMAIN

from .conftest import MAZDA, setup_entry

FIGURES = {
    "runningCostThisYear": 812.5,
    "costPerKmThisYear": 0.21,
    "consumptionLitresPer100Km": 6.4,
    "totalCostOfOwnership": 15230.0,
    "runningCostByMonth": [{"month": "2026-01", "cost": 812.5}],
}
KEYS = (
    "running_cost_this_year",
    "cost_per_km_this_year",
    "consumption",
    "total_cost_of_ownership",
)


def _entity(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> er.RegistryEntry:
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_{MAZDA['id']}_{key}"
    )
    assert entity_id is not None
    return registry.async_get(entity_id)


def _state(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> State:
    state = hass.states.get(_entity(hass, entry, key).entity_id)
    assert state is not None
    return state


@pytest.mark.parametrize(
    ("key", "value", "unit", "device_class", "state_class", "precision", "name"),
    [
        (
            "running_cost_this_year",
            "812.5",
            "EUR",
            SensorDeviceClass.MONETARY,
            SensorStateClass.TOTAL,
            2,
            "Running cost this year",
        ),
        (
            "cost_per_km_this_year",
            "0.21",
            "EUR/km",
            None,
            SensorStateClass.MEASUREMENT,
            2,
            "Cost per km this year",
        ),
        (
            "consumption",
            "6.4",
            "L/100 km",
            None,
            SensorStateClass.MEASUREMENT,
            1,
            "Fuel consumption",
        ),
        (
            "total_cost_of_ownership",
            "15230.0",
            "EUR",
            SensorDeviceClass.MONETARY,
            SensorStateClass.TOTAL,
            2,
            "Total cost of ownership",
        ),
    ],
)
async def test_figure_sensor(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
    key: str,
    value: str,
    unit: str,
    device_class: SensorDeviceClass | None,
    state_class: SensorStateClass,
    precision: int,
    name: str,
) -> None:
    summary["vehicles"][0]["figures"] = FIGURES
    mock_summary(summary)
    await setup_entry(hass, mock_config_entry)

    state = _state(hass, mock_config_entry, key)
    assert state.state == value
    assert state.name == f"Mazda3 {name}"
    assert state.attributes[ATTR_UNIT_OF_MEASUREMENT] == unit
    assert state.attributes.get(ATTR_DEVICE_CLASS) == device_class
    assert state.attributes["state_class"] == state_class

    entity = _entity(hass, mock_config_entry, key)
    assert entity.options["sensor"]["suggested_display_precision"] == precision
    device = dr.async_get(hass).async_get(entity.device_id)
    assert device is not None
    assert device.identifiers == {
        (DOMAIN, f"{mock_config_entry.entry_id}_{MAZDA['id']}")
    }


@pytest.mark.parametrize(
    "vehicle_fields",
    [
        {},
        {"figures": None},
        {"figures": {}},
        {"figures": dict.fromkeys(FIGURES)},
    ],
    ids=["missing", "null-object", "empty-object", "null-values"],
)
async def test_missing_figures_are_unknown(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
    vehicle_fields: dict[str, Any],
) -> None:
    summary["vehicles"][0].update(vehicle_fields)
    mock_summary(summary)
    await setup_entry(hass, mock_config_entry)

    for key in KEYS:
        assert _state(hass, mock_config_entry, key).state == STATE_UNKNOWN


async def test_zero_stays_zero(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    summary["vehicles"][0]["figures"] = {
        "runningCostThisYear": 0,
        "costPerKmThisYear": 0,
        "consumptionLitresPer100Km": 0,
        "totalCostOfOwnership": 0,
    }
    mock_summary(summary)
    await setup_entry(hass, mock_config_entry)

    for key in KEYS:
        assert _state(hass, mock_config_entry, key).state == "0"


async def test_figure_updates_on_poll(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    summary["vehicles"][0]["figures"] = dict(FIGURES)
    mock_summary(summary)
    await setup_entry(hass, mock_config_entry)

    summary["vehicles"][0]["figures"]["runningCostThisYear"] = 900.25
    summary["vehicles"][0]["figures"]["consumptionLitresPer100Km"] = None
    mock_summary(summary)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=15))
    await hass.async_block_till_done()

    assert _state(hass, mock_config_entry, "running_cost_this_year").state == "900.25"
    assert _state(hass, mock_config_entry, "consumption").state == STATE_UNKNOWN
