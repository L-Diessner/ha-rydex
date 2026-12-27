"""Tests for the reminder and due list sensors."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from homeassistant.components.sensor import SensorStateClass
from homeassistant.const import CONF_API_TOKEN, CONF_URL, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.rydex.const import DOMAIN

from .conftest import MAZDA, TOKEN, URL, setup_entry

COMPONENT = Path(__file__).parent.parent / "custom_components" / "rydex"
ATTRIBUTES = (
    "key",
    "kind",
    "status",
    "due_date",
    "due_odometer",
    "days_left",
    "km_left",
    "grace_until",
)
SLUGS = (
    "inspection",
    "oil",
    "oil_filter",
    "air_filter",
    "cabin_filter",
    "fuel_filter",
    "spark_plugs",
    "brake_pads",
    "brake_discs",
    "brake_fluid",
    "coolant",
    "timing_belt",
    "gearbox_oil",
    "chain_kit",
    "fork_oil",
    "valve_clearance",
)


def _reminder(**overrides: Any) -> dict[str, Any]:
    return {
        "key": "service:OIL",
        "kind": "SERVICE",
        "serviceType": "OIL",
        "customServiceType": None,
        "status": "overdue",
        "dueDate": "2026-11-01",
        "dueOdometer": 48000,
        "daysLeft": -56,
        "kmLeft": -210,
        "graceUntil": None,
        "customFieldName": None,
    } | overrides


async def _setup(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    entry: MockConfigEntry,
    summary: dict[str, Any],
    reminders: list[dict[str, Any]],
) -> None:
    summary["vehicles"][0]["reminders"] = reminders
    mock_summary(summary)
    await setup_entry(hass, entry)


async def _poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=15))
    await hass.async_block_till_done()


def _state(hass: HomeAssistant, unique_id: str) -> State:
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, unique_id)
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert state is not None
    return state


def _vehicle_state(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> State:
    return _state(hass, f"{entry.entry_id}_{MAZDA['id']}_{key}")


@pytest.mark.parametrize(
    ("statuses", "overdue", "due_soon"),
    [
        ([], "0", "0"),
        (["upcoming"], "0", "0"),
        (["overdue", "overdue", "due_soon", "upcoming"], "2", "1"),
    ],
)
async def test_counts(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
    statuses: list[str],
    overdue: str,
    due_soon: str,
) -> None:
    reminders = [_reminder(key=str(i), status=s) for i, s in enumerate(statuses)]
    await _setup(hass, mock_summary, mock_config_entry, summary, reminders)

    for key, expected in (
        ("overdue_reminders", overdue),
        ("due_soon_reminders", due_soon),
    ):
        state = _vehicle_state(hass, mock_config_entry, key)
        assert state.state == expected
        assert state.attributes["state_class"] == SensorStateClass.MEASUREMENT


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({}, "oil"),
        ({"serviceType": "BRAKE_FLUID"}, "brake_fluid"),
        ({"serviceType": None, "customServiceType": "Wiper blades"}, "Wiper blades"),
        ({"kind": "INSPECTION", "serviceType": None}, "inspection"),
        (
            {
                "kind": "CUSTOM_FIELD",
                "serviceType": None,
                "customFieldName": "Vignette",
            },
            "Vignette",
        ),
        ({"kind": "TYRE_SWAP", "serviceType": None}, "tyre_swap"),
        ({"serviceType": None}, "service"),
        ({"kind": "CUSTOM_FIELD", "serviceType": None}, "custom_field"),
        (
            {"serviceType": None, "customServiceType": "x" * 300},
            "x" * 255,
        ),
    ],
)
async def test_next_reminder_state(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
    overrides: dict[str, Any],
    expected: str,
) -> None:
    reminders = [_reminder(**overrides), _reminder(key="second", serviceType="COOLANT")]
    await _setup(hass, mock_summary, mock_config_entry, summary, reminders)

    state = _vehicle_state(hass, mock_config_entry, "next_reminder")
    assert state.state == expected
    assert "device_class" not in state.attributes


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        (
            {},
            ("service:OIL", "service", "overdue", "2026-11-01", 48000, -56, -210, None),
        ),
        (
            {
                "key": "inspection",
                "kind": "INSPECTION",
                "serviceType": None,
                "status": "due_soon",
                "dueDate": "2026-12-01",
                "dueOdometer": None,
                "daysLeft": -26,
                "kmLeft": None,
                "graceUntil": "2027-02-01",
            },
            (
                "inspection",
                "inspection",
                "due_soon",
                "2026-12-01",
                None,
                -26,
                None,
                "2027-02-01",
            ),
        ),
        (
            {"dueDate": None},
            ("service:OIL", "service", "overdue", None, 48000, -56, -210, None),
        ),
    ],
)
async def test_next_reminder_attributes(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
    overrides: dict[str, Any],
    expected: tuple[Any, ...],
) -> None:
    await _setup(
        hass, mock_summary, mock_config_entry, summary, [_reminder(**overrides)]
    )

    attributes = _vehicle_state(hass, mock_config_entry, "next_reminder").attributes
    assert {name: attributes[name] for name in ATTRIBUTES} == dict(
        zip(ATTRIBUTES, expected, strict=True)
    )


async def test_no_reminders_is_unknown(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    await _setup(hass, mock_summary, mock_config_entry, summary, [])

    state = _vehicle_state(hass, mock_config_entry, "next_reminder")
    assert state.state == STATE_UNKNOWN
    assert not set(ATTRIBUTES) & set(state.attributes)


async def test_removed_reminder_updates_sensors(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    reminders = [
        _reminder(),
        _reminder(key="service:COOLANT", serviceType="COOLANT", status="due_soon"),
    ]
    await _setup(hass, mock_summary, mock_config_entry, summary, reminders)

    summary["vehicles"][0]["reminders"] = reminders[1:]
    mock_summary(summary)
    await _poll(hass)

    entry = mock_config_entry
    assert _vehicle_state(hass, entry, "overdue_reminders").state == "0"
    assert _vehicle_state(hass, entry, "due_soon_reminders").state == "1"
    state = _vehicle_state(hass, entry, "next_reminder")
    assert state.state == "coolant"
    assert state.attributes["key"] == "service:COOLANT"

    summary["vehicles"][0]["reminders"] = []
    mock_summary(summary)
    await _poll(hass)

    assert _vehicle_state(hass, entry, "due_soon_reminders").state == "0"
    state = _vehicle_state(hass, entry, "next_reminder")
    assert state.state == STATE_UNKNOWN
    assert "key" not in state.attributes


async def test_due_list_per_entry_on_service_device(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    second = MockConfigEntry(
        domain=DOMAIN,
        title="second",
        data={CONF_URL: URL, CONF_API_TOKEN: TOKEN + "2"},
    )
    await setup_entry(hass, mock_config_entry)
    await setup_entry(hass, second)

    for entry in (mock_config_entry, second):
        entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        (entity,) = [e for e in entities if e.unique_id.endswith("_due_list")]
        assert entity.unique_id == f"{entry.entry_id}_due_list"

        state = _state(hass, entity.unique_id)
        assert state.state == "2"
        assert state.attributes["state_class"] == SensorStateClass.MEASUREMENT

        device = dr.async_get(hass).async_get(entity.device_id)
        assert device is not None
        assert device.identifiers == {(DOMAIN, entry.entry_id)}
        assert device.entry_type is dr.DeviceEntryType.SERVICE
        assert device.name == entry.title


async def test_missing_due_list_count_is_unknown(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    del summary["dueListCount"]
    mock_summary(summary)
    await setup_entry(hass, mock_config_entry)

    state = _state(hass, f"{mock_config_entry.entry_id}_due_list")
    assert state.state == STATE_UNKNOWN


@pytest.mark.parametrize("file", ["strings.json", "translations/de.json"])
def test_every_slug_has_a_state_translation(file: str) -> None:
    strings = json.loads((COMPONENT / file).read_text(encoding="utf-8"))
    states = strings["entity"]["sensor"]["next_reminder"]["state"]

    assert not [slug for slug in SLUGS if not states.get(slug)]
