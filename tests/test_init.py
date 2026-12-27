"""Tests for setup, coordinator and repairs."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_API_TOKEN, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.rydex.const import DOMAIN

from .conftest import TOKEN, URL, VESPA, setup_entry


async def _poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=15))
    await hass.async_block_till_done()


async def test_setup_and_unload(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    await setup_entry(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED

    await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


async def test_setup_retry_when_unreachable(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    mock_summary(status=500)
    await setup_entry(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_auth_failure_starts_reauth(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    mock_summary(status=401)
    await setup_entry(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    assert any(hass.config_entries.flow.async_progress_by_handler(DOMAIN))


async def test_poll_auth_failure_starts_reauth(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    await setup_entry(hass, mock_config_entry)
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)

    mock_summary(status=401)
    await _poll(hass)

    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [f["context"]["source"] for f in flows] == ["reauth"]


async def test_poll_interval_is_15_minutes(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    await setup_entry(hass, mock_config_entry)
    assert mock_config_entry.runtime_data.update_interval == timedelta(minutes=15)


async def test_unsupported_api_version_repair_issue(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    await setup_entry(hass, mock_config_entry)
    registry = ir.async_get(hass)
    issue_id = f"unsupported_api_version_{mock_config_entry.entry_id}"
    assert registry.async_get_issue(DOMAIN, issue_id) is None

    mock_summary({"apiVersion": 2, "vehicles": []})
    await _poll(hass)

    issue = registry.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_key == "unsupported_api_version"
    assert issue.translation_placeholders == {"api_version": "2", "supported": "1"}
    assert issue.severity is ir.IssueSeverity.ERROR
    assert not issue.is_fixable

    mock_summary(summary)
    await _poll(hass)
    assert registry.async_get_issue(DOMAIN, issue_id) is None


async def test_issue_on_first_setup_with_unsupported_version(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    mock_summary({"apiVersion": 2, "vehicles": []})
    await setup_entry(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert ir.async_get(hass).async_get_issue(
        DOMAIN, f"unsupported_api_version_{mock_config_entry.entry_id}"
    )


def _vehicle_devices(
    hass: HomeAssistant, entry: MockConfigEntry
) -> list[dr.DeviceEntry]:
    return [
        device
        for device in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
        if device.entry_type is None
    ]


async def test_vehicle_device_removed_when_vehicle_disappears(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    summary["vehicles"].append(deepcopy(VESPA))
    mock_summary(summary)
    await setup_entry(hass, mock_config_entry)
    assert {d.name for d in _vehicle_devices(hass, mock_config_entry)} == {
        "Mazda3",
        "Vespa",
    }

    summary["vehicles"].pop()
    mock_summary(summary)
    await _poll(hass)

    assert {d.name for d in _vehicle_devices(hass, mock_config_entry)} == {"Mazda3"}


async def test_remove_config_entry_device(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    from custom_components.rydex import async_remove_config_entry_device

    await setup_entry(hass, mock_config_entry)
    (device,) = _vehicle_devices(hass, mock_config_entry)
    assert not await async_remove_config_entry_device(
        hass, mock_config_entry, device
    )

    mock_summary({"apiVersion": 1, "vehicles": []})
    mock_config_entry.runtime_data.data = (
        await mock_config_entry.runtime_data.client.async_get_summary()
    )
    assert await async_remove_config_entry_device(hass, mock_config_entry, device)


async def test_two_entries_share_vehicle(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    second = MockConfigEntry(
        domain=DOMAIN,
        title="rydex.local",
        data={CONF_URL: URL, CONF_API_TOKEN: TOKEN + "2"},
    )
    await setup_entry(hass, mock_config_entry)
    await setup_entry(hass, second)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert second.state is ConfigEntryState.LOADED
    assert len(_vehicle_devices(hass, mock_config_entry)) == 1
    assert len(_vehicle_devices(hass, second)) == 1
    assert (
        _vehicle_devices(hass, mock_config_entry)[0].id
        != _vehicle_devices(hass, second)[0].id
    )
    states = [
        s for s in hass.states.async_all("sensor") if s.name == "Mazda3 Odometer reading"
    ]
    assert len(states) == 2
