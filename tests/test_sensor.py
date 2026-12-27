"""Tests for the Rydex sensors."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_UNIT_OF_MEASUREMENT,
    CONF_API_TOKEN,
    CONF_URL,
    STATE_UNAVAILABLE,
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

from .conftest import MAZDA, TOKEN, URL, VESPA, setup_entry


async def _poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=15))
    await hass.async_block_till_done()


def _entities(hass: HomeAssistant, entry: MockConfigEntry) -> list[er.RegistryEntry]:
    return [
        entity
        for entity in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
        if entity.unique_id.endswith("_odometer")
    ]


def _odometer_states(hass: HomeAssistant) -> list[State]:
    return [
        state
        for state in hass.states.async_all("sensor")
        if state.attributes.get(ATTR_DEVICE_CLASS) == SensorDeviceClass.DISTANCE
    ]


async def test_odometer_sensor(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    await setup_entry(hass, mock_config_entry)

    (entity,) = _entities(hass, mock_config_entry)
    assert entity.unique_id == f"{mock_config_entry.entry_id}_{MAZDA['id']}_odometer"
    state = hass.states.get(entity.entity_id)
    assert state is not None
    assert state.state == "48210"
    assert state.attributes[ATTR_UNIT_OF_MEASUREMENT] == "km"
    assert state.attributes[ATTR_DEVICE_CLASS] == SensorDeviceClass.DISTANCE
    assert state.attributes["state_class"] == SensorStateClass.TOTAL_INCREASING
    assert state.name == "Mazda3 Odometer reading"

    device = dr.async_get(hass).async_get(entity.device_id)
    assert device is not None
    assert device.name == "Mazda3"
    assert device.manufacturer == "Rydex"
    assert device.model == "CAR"
    assert device.identifiers == {(DOMAIN, f"{mock_config_entry.entry_id}_{MAZDA['id']}")}


async def test_null_odometer_is_unknown(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    summary["vehicles"][0]["currentOdometer"] = None
    mock_summary(summary)
    await setup_entry(hass, mock_config_entry)

    (entity,) = _entities(hass, mock_config_entry)
    assert hass.states.get(entity.entity_id).state == STATE_UNKNOWN


async def test_value_updates_on_poll(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    await setup_entry(hass, mock_config_entry)
    (entity,) = _entities(hass, mock_config_entry)

    summary["vehicles"][0]["currentOdometer"] = 48300
    mock_summary(summary)
    await _poll(hass)

    assert hass.states.get(entity.entity_id).state == "48300"


async def test_vehicle_added_later_appears_without_reload(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    await setup_entry(hass, mock_config_entry)
    assert len(_entities(hass, mock_config_entry)) == 1

    summary["vehicles"].append(deepcopy(VESPA))
    mock_summary(summary)
    await _poll(hass)

    entities = _entities(hass, mock_config_entry)
    assert len(entities) == 2
    states = {hass.states.get(e.entity_id).name: hass.states.get(e.entity_id).state for e in entities}
    assert states == {"Mazda3 Odometer reading": "48210", "Vespa Odometer reading": "1200"}


async def test_removed_vehicle_disappears_and_can_return(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    summary["vehicles"].append(deepcopy(VESPA))
    mock_summary(summary)
    await setup_entry(hass, mock_config_entry)
    assert len(_entities(hass, mock_config_entry)) == 2

    both = deepcopy(summary)
    summary["vehicles"].pop()
    mock_summary(summary)
    await _poll(hass)

    entities = _entities(hass, mock_config_entry)
    assert [e.unique_id for e in entities] == [
        f"{mock_config_entry.entry_id}_{MAZDA['id']}_odometer"
    ]
    assert len(_odometer_states(hass)) == 1
    assert (
        dr.async_get(hass).async_get_device_by_identifier(
            (DOMAIN, f"{mock_config_entry.entry_id}_{VESPA['id']}"),
            mock_config_entry.entry_id,
        )
        is None
    )

    mock_summary(both)
    await _poll(hass)

    entities = _entities(hass, mock_config_entry)
    assert len(entities) == 2
    vespa = next(e for e in entities if VESPA["id"] in e.unique_id)
    state = hass.states.get(vespa.entity_id)
    assert state is not None
    assert state.state == "1200"
    assert state.state != STATE_UNAVAILABLE


async def test_two_entries_two_entities_same_vehicle(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    second = MockConfigEntry(
        domain=DOMAIN, data={CONF_URL: URL, CONF_API_TOKEN: TOKEN + "2"}
    )
    await setup_entry(hass, mock_config_entry)
    await setup_entry(hass, second)

    assert len(_entities(hass, mock_config_entry)) == 1
    assert len(_entities(hass, second)) == 1
    assert len(_odometer_states(hass)) == 2
