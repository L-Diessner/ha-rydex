"""Client for the Rydex Home Assistant summary API."""

from __future__ import annotations

from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

import aiohttp

from .const import SUPPORTED_API_VERSION

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
SUMMARY_PATH = "/api/integrations/home-assistant/summary"


class RydexError(Exception):
    """Base error for Rydex."""


class RydexConnectionError(RydexError):
    """Rydex could not be reached or returned an unusable response."""


class RydexAuthError(RydexError):
    """The token was rejected."""


class RydexApiVersionError(RydexError):
    """The server speaks an unsupported API version."""

    def __init__(self, api_version: int | None) -> None:
        super().__init__(f"Unsupported Rydex API version: {api_version}")
        self.api_version = api_version


@dataclass(frozen=True)
class RydexVehicle:
    """A vehicle in the summary."""

    id: str
    name: str
    kind: str
    current_odometer: int | None


@dataclass(frozen=True)
class RydexSummary:
    """The Rydex summary."""

    api_version: int
    vehicles: dict[str, RydexVehicle]


class RydexApiClient:
    """Talks to a Rydex server."""

    def __init__(self, session: aiohttp.ClientSession, url: str, token: str) -> None:
        self._session = session
        self._url = url.rstrip("/")
        self._token = token

    async def async_get_summary(self) -> RydexSummary:
        """Fetch and parse the summary."""
        try:
            async with self._session.get(
                f"{self._url}{SUMMARY_PATH}",
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=REQUEST_TIMEOUT,
            ) as response:
                if response.status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN):
                    raise RydexAuthError("Token rejected")
                if response.status >= HTTPStatus.BAD_REQUEST:
                    raise RydexConnectionError(f"Unexpected status {response.status}")
                data = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise RydexConnectionError(str(err)) from err

        return _parse_summary(data)


def _parse_summary(data: Any) -> RydexSummary:
    if not isinstance(data, dict):
        raise RydexConnectionError("Invalid response")

    api_version = data.get("apiVersion")
    if (
        not isinstance(api_version, int)
        or isinstance(api_version, bool)
        or api_version != SUPPORTED_API_VERSION
    ):
        raise RydexApiVersionError(
            api_version
            if isinstance(api_version, int) and not isinstance(api_version, bool)
            else None
        )

    vehicles: dict[str, RydexVehicle] = {}
    try:
        for item in data["vehicles"]:
            odometer = item.get("currentOdometer")
            vehicles[item["id"]] = RydexVehicle(
                id=item["id"],
                name=item["name"],
                kind=item["kind"],
                current_odometer=odometer if isinstance(odometer, int) else None,
            )
    except (KeyError, TypeError, AttributeError) as err:
        raise RydexConnectionError("Invalid vehicle data") from err

    return RydexSummary(api_version=api_version, vehicles=vehicles)
