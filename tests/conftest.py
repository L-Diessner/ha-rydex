"""Fixtures for Rydex tests."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import Any

import pytest
from homeassistant.const import CONF_API_TOKEN, CONF_URL
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.rydex.const import DOMAIN

URL = "http://rydex.local"
TOKEN = "rydex_testtoken"
SUMMARY_URL = f"{URL}/api/integrations/home-assistant/summary"

MAZDA = {
    "id": "3f2c0000-0000-0000-0000-000000000001",
    "name": "Mazda3",
    "kind": "CAR",
    "currentOdometer": 48210,
    "photoVersion": None,
}
VESPA = {
    "id": "3f2c0000-0000-0000-0000-000000000002",
    "name": "Vespa",
    "kind": "MOTORBIKE",
    "currentOdometer": 1200,
    "photoVersion": "3",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading of the custom integration."""


@pytest.fixture
def summary() -> dict[str, Any]:
    """A valid summary with extra unknown fields."""
    return {
        "apiVersion": 1,
        "dueListCount": 2,
        "reminders": [],
        "vehicles": [deepcopy(MAZDA)],
    }


@pytest.fixture
def mock_summary(
    aioclient_mock: AiohttpClientMocker, summary: dict[str, Any]
) -> Callable[..., None]:
    """Return a helper that (re)registers the mocked summary response."""

    def _mock(payload: dict[str, Any] | None = None, **kwargs: Any) -> None:
        aioclient_mock.clear_requests()
        if "status" in kwargs or "exc" in kwargs:
            aioclient_mock.get(SUMMARY_URL, **kwargs)
        else:
            aioclient_mock.get(SUMMARY_URL, json=payload or summary)

    _mock()
    return _mock


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """A config entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="rydex.local",
        data={CONF_URL: URL, CONF_API_TOKEN: TOKEN},
    )


async def setup_entry(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Add and set up an entry."""
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
