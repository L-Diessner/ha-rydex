"""Tests for the Rydex vehicle photos."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from copy import deepcopy
from datetime import timedelta
from http import HTTPStatus
from typing import Any

import pytest
from homeassistant.components.image import async_get_image
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from .conftest import MAZDA, TOKEN, URL, VESPA, setup_entry

PNG = b"\x89PNG\r\n\x1a\n transparent"
NEW_PNG = b"\x89PNG\r\n\x1a\n repainted"


def _photo_url(vehicle: dict[str, Any]) -> str:
    return f"{URL}/api/integrations/home-assistant/vehicles/{vehicle['id']}/photo"


def _mock_photo(
    aioclient_mock: AiohttpClientMocker,
    content: bytes = PNG,
    vehicle: dict[str, Any] = VESPA,
    **kwargs: Any,
) -> None:
    kwargs.setdefault("headers", {"Content-Type": "image/png"})
    aioclient_mock.get(_photo_url(vehicle), content=content, **kwargs)


def _photo_calls(aioclient_mock: AiohttpClientMocker) -> list[Any]:
    return [call for call in aioclient_mock.mock_calls if call[1].path.endswith("/photo")]


def _entity_id(
    hass: HomeAssistant, entry: MockConfigEntry, vehicle: dict[str, Any] = VESPA
) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        "image", "rydex", f"{entry.entry_id}_{vehicle['id']}_photo"
    )
    assert entity_id is not None
    return entity_id


async def _poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=15))
    await hass.async_block_till_done()


@pytest.fixture
def summary() -> dict[str, Any]:
    """A summary with one vehicle that has a photo."""
    return {"apiVersion": 1, "vehicles": [deepcopy(VESPA)]}


async def test_photo_is_served_and_downloaded_once(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    _mock_photo(aioclient_mock)
    await setup_entry(hass, mock_config_entry)
    entity_id = _entity_id(hass, mock_config_entry)

    state = hass.states.get(entity_id)
    assert state.name == "Vespa"
    assert dt_util.parse_datetime(state.state) is not None
    assert not _photo_calls(aioclient_mock)

    client = await hass_client()
    response = await client.get(f"/api/image_proxy/{entity_id}")
    assert response.status == HTTPStatus.OK
    assert response.content_type == "image/png"
    assert await response.read() == PNG

    assert (await async_get_image(hass, entity_id)).content == PNG
    (call,) = _photo_calls(aioclient_mock)
    assert call[3]["Authorization"] == f"Bearer {TOKEN}"


async def test_only_a_new_version_downloads_and_changes_state(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    _mock_photo(aioclient_mock)
    await setup_entry(hass, mock_config_entry)
    entity_id = _entity_id(hass, mock_config_entry)
    await async_get_image(hass, entity_id)
    first = hass.states.get(entity_id).state

    mock_summary(summary)
    _mock_photo(aioclient_mock, NEW_PNG)
    await _poll(hass)

    assert hass.states.get(entity_id).state == first
    assert (await async_get_image(hass, entity_id)).content == PNG
    assert not _photo_calls(aioclient_mock)

    summary["vehicles"][0]["photoVersion"] = "4"
    mock_summary(summary)
    _mock_photo(aioclient_mock, b"jpeg", headers={"Content-Type": "image/jpeg"})
    await _poll(hass)

    assert hass.states.get(entity_id).state > first
    image = await async_get_image(hass, entity_id)
    assert (image.content, image.content_type) == (b"jpeg", "image/jpeg")
    assert len(_photo_calls(aioclient_mock)) == 1


async def test_unavailable_until_a_photo_appears(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    summary["vehicles"][0]["photoVersion"] = None
    mock_summary(summary)
    await setup_entry(hass, mock_config_entry)
    entity_id = _entity_id(hass, mock_config_entry)

    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
    with pytest.raises(HomeAssistantError):
        await async_get_image(hass, entity_id)
    assert not _photo_calls(aioclient_mock)

    summary["vehicles"][0]["photoVersion"] = "1"
    mock_summary(summary)
    _mock_photo(aioclient_mock)
    await _poll(hass)

    assert dt_util.parse_datetime(hass.states.get(entity_id).state) is not None
    assert (await async_get_image(hass, entity_id)).content == PNG


@pytest.mark.parametrize(
    "failure",
    [
        {"status": HTTPStatus.NOT_FOUND},
        {"status": HTTPStatus.INTERNAL_SERVER_ERROR},
        {"status": HTTPStatus.UNAUTHORIZED},
        {"exc": TimeoutError()},
        {"headers": {"Content-Type": "text/html"}},
        {"content": b""},
    ],
)
async def test_failure_is_not_cached(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    failure: dict[str, Any],
) -> None:
    _mock_photo(aioclient_mock, **failure)
    await setup_entry(hass, mock_config_entry)
    entity_id = _entity_id(hass, mock_config_entry)

    with pytest.raises(HomeAssistantError):
        await async_get_image(hass, entity_id)
    assert len(_photo_calls(aioclient_mock)) == 1

    mock_summary()
    _mock_photo(aioclient_mock)

    assert (await async_get_image(hass, entity_id)).content == PNG
    assert len(_photo_calls(aioclient_mock)) == 1


def _mock_slow_photo(
    aioclient_mock: AiohttpClientMocker,
) -> tuple[asyncio.Event, asyncio.Event]:
    started, release = asyncio.Event(), asyncio.Event()

    async def _respond(method: str, url: Any, data: Any) -> AiohttpClientMockResponse:
        started.set()
        await release.wait()
        return AiohttpClientMockResponse(
            method, url, response=PNG, headers={"Content-Type": "image/png"}
        )

    aioclient_mock.get(_photo_url(VESPA), side_effect=_respond)
    return started, release


async def test_concurrent_requests_download_once(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
) -> None:
    started, release = _mock_slow_photo(aioclient_mock)
    await setup_entry(hass, mock_config_entry)
    entity_id = _entity_id(hass, mock_config_entry)

    requests = [asyncio.create_task(async_get_image(hass, entity_id)) for _ in range(2)]
    await started.wait()
    release.set()
    images = await asyncio.gather(*requests)

    assert [image.content for image in images] == [PNG, PNG]
    assert len(_photo_calls(aioclient_mock)) == 1


async def test_version_change_during_download(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    started, release = _mock_slow_photo(aioclient_mock)
    await setup_entry(hass, mock_config_entry)
    entity_id = _entity_id(hass, mock_config_entry)

    request = asyncio.create_task(async_get_image(hass, entity_id))
    await started.wait()
    summary["vehicles"][0]["photoVersion"] = "4"
    mock_summary(summary)
    _mock_photo(aioclient_mock, NEW_PNG)
    await mock_config_entry.runtime_data.async_refresh()
    release.set()

    assert (await request).content == PNG
    assert (await async_get_image(hass, entity_id)).content == NEW_PNG


async def test_new_vehicle_gets_an_image(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_summary: Callable[..., None],
    mock_config_entry: MockConfigEntry,
    summary: dict[str, Any],
) -> None:
    await setup_entry(hass, mock_config_entry)

    summary["vehicles"].append({**MAZDA, "photoVersion": "1"})
    mock_summary(summary)
    _mock_photo(aioclient_mock, vehicle=MAZDA)
    await _poll(hass)

    entity_id = _entity_id(hass, mock_config_entry, MAZDA)
    assert hass.states.get(entity_id).state != STATE_UNAVAILABLE
    assert (await async_get_image(hass, entity_id)).content == PNG
