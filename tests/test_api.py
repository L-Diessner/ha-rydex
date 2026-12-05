"""Tests for the Rydex API client."""

from __future__ import annotations

from typing import Any

import aiohttp
import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.rydex.api import (
    RydexApiClient,
    RydexApiVersionError,
    RydexAuthError,
    RydexConnectionError,
)

from .conftest import SUMMARY_URL, TOKEN, URL


def _client(hass: HomeAssistant, url: str = URL) -> RydexApiClient:
    return RydexApiClient(async_get_clientsession(hass), url, TOKEN)


async def test_parses_summary_and_ignores_unknown_fields(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, summary: dict[str, Any]
) -> None:
    summary["vehicles"].append(
        {"id": "b", "name": "Bike", "kind": "BIKE", "currentOdometer": None, "x": 1}
    )
    aioclient_mock.get(SUMMARY_URL, json=summary)

    result = await _client(hass).async_get_summary()

    assert result.api_version == 1
    assert set(result.vehicles) == {summary["vehicles"][0]["id"], "b"}
    assert result.vehicles["b"].current_odometer is None
    assert result.vehicles[summary["vehicles"][0]["id"]].current_odometer == 48210


async def test_sends_bearer_token_and_strips_trailing_slash(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, summary: dict[str, Any]
) -> None:
    aioclient_mock.get(SUMMARY_URL, json=summary)

    await _client(hass, URL + "/").async_get_summary()

    assert aioclient_mock.mock_calls[0][3]["Authorization"] == f"Bearer {TOKEN}"


@pytest.mark.parametrize("status", [401, 403])
async def test_auth_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int
) -> None:
    aioclient_mock.get(SUMMARY_URL, status=status)
    with pytest.raises(RydexAuthError):
        await _client(hass).async_get_summary()


@pytest.mark.parametrize("status", [500, 502, 404])
async def test_http_error_is_connection_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int
) -> None:
    aioclient_mock.get(SUMMARY_URL, status=status)
    with pytest.raises(RydexConnectionError):
        await _client(hass).async_get_summary()


@pytest.mark.parametrize("exc", [aiohttp.ClientError, TimeoutError])
async def test_network_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, exc: type[Exception]
) -> None:
    aioclient_mock.get(SUMMARY_URL, exc=exc)
    with pytest.raises(RydexConnectionError):
        await _client(hass).async_get_summary()


async def test_invalid_json(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(SUMMARY_URL, text="<html>nope</html>")
    with pytest.raises(RydexConnectionError):
        await _client(hass).async_get_summary()


@pytest.mark.parametrize("payload", [[], {"apiVersion": 1}, {"apiVersion": 1, "vehicles": [{"id": "a"}]}])
async def test_malformed_payload(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, payload: Any
) -> None:
    aioclient_mock.get(SUMMARY_URL, json=payload)
    with pytest.raises(RydexConnectionError):
        await _client(hass).async_get_summary()


@pytest.mark.parametrize("version", [2, 0, "1", None])
async def test_unsupported_api_version(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, version: Any
) -> None:
    aioclient_mock.get(SUMMARY_URL, json={"apiVersion": version, "vehicles": []})
    with pytest.raises(RydexApiVersionError) as err:
        await _client(hass).async_get_summary()
    assert err.value.api_version == (version if isinstance(version, int) else None)
