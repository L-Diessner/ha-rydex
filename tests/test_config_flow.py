"""Tests for the Rydex config flow."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import aiohttp
import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_API_TOKEN, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rydex.const import DOMAIN

from .conftest import TOKEN, URL, setup_entry


async def _start(hass: HomeAssistant, url: str = URL, token: str = TOKEN):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: url, CONF_API_TOKEN: token}
    )


async def test_user_flow_success(
    hass: HomeAssistant, mock_summary: Callable[..., None]
) -> None:
    result = await _start(hass, URL + "/")

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "rydex.local"
    assert result["data"] == {CONF_URL: URL, CONF_API_TOKEN: TOKEN}


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"exc": aiohttp.ClientError}, "cannot_connect"),
        ({"status": 500}, "cannot_connect"),
        ({"status": 401}, "invalid_auth"),
        ({"status": 403}, "invalid_auth"),
        ({"payload": {"apiVersion": 2, "vehicles": []}}, "unsupported_api_version"),
    ],
)
async def test_user_flow_errors_then_recovers(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    summary: dict[str, Any],
    kwargs: dict[str, Any],
    error: str,
) -> None:
    mock_summary(**kwargs)
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    mock_summary(summary)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: URL, CONF_API_TOKEN: TOKEN}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_invalid_url(
    hass: HomeAssistant, mock_summary: Callable[..., None]
) -> None:
    result = await _start(hass, "not a url")
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_URL: "invalid_url"}


async def test_user_flow_unknown_error(
    hass: HomeAssistant, mock_summary: Callable[..., None]
) -> None:
    mock_summary(exc=RuntimeError)
    result = await _start(hass)
    assert result["errors"] == {"base": "unknown"}


async def test_already_configured_same_url_and_token(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    mock_config_entry.add_to_hass(hass)
    result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_same_url_different_token_allowed(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    mock_config_entry.add_to_hass(hass)
    result = await _start(hass, token="rydex_other")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert len(hass.config_entries.async_entries(DOMAIN)) == 2


async def test_reauth_flow(
    hass: HomeAssistant,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    await setup_entry(hass, mock_config_entry)

    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    mock_summary(status=401)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_TOKEN: "rydex_bad"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    mock_summary()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_TOKEN: "rydex_new"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_API_TOKEN] == "rydex_new"
    assert mock_config_entry.data[CONF_URL] == URL
