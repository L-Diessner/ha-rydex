"""Client for the Rydex Home Assistant summary API."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from http import HTTPStatus
from typing import Any

import aiohttp

from .const import SUPPORTED_API_VERSION

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
API_PATH = "/api/integrations/home-assistant"
SUMMARY_PATH = f"{API_PATH}/summary"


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
class RydexFigures:
    """A vehicle's figures, in EUR and litres; None where Rydex has no figure."""

    running_cost_this_year: float | None = None
    cost_per_km_this_year: float | None = None
    consumption: float | None = None
    total_cost_of_ownership: float | None = None


@dataclass(frozen=True)
class RydexReminder:
    """A reminder on the due list; days and km left are negative once overdue."""

    key: str
    kind: str
    status: str
    service_type: str | None = None
    custom_service_type: str | None = None
    custom_field_name: str | None = None
    due_date: date | None = None
    due_odometer: int | None = None
    days_left: int | None = None
    km_left: int | None = None
    grace_until: date | None = None


@dataclass(frozen=True)
class RydexVehicle:
    """A vehicle in the summary; reminders come most urgent first."""

    id: str
    name: str
    kind: str
    current_odometer: int | None
    photo_version: str | None = None
    figures: RydexFigures = RydexFigures()
    reminders: tuple[RydexReminder, ...] = ()


@dataclass(frozen=True)
class RydexPhoto:
    """A vehicle photo."""

    content: bytes
    content_type: str


@dataclass(frozen=True)
class RydexSummary:
    """The Rydex summary."""

    api_version: int
    vehicles: dict[str, RydexVehicle]
    due_list_count: int | None = None


class RydexApiClient:
    """Talks to a Rydex server."""

    def __init__(self, session: aiohttp.ClientSession, url: str, token: str) -> None:
        self._session = session
        self._url = url.rstrip("/")
        self._token = token

    async def async_get_summary(self) -> RydexSummary:
        """Fetch and parse the summary."""
        try:
            async with self._get(SUMMARY_PATH) as response:
                _raise_for_status(response)
                data = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise RydexConnectionError(str(err)) from err

        return _parse_summary(data)

    async def async_get_photo(self, vehicle_id: str) -> RydexPhoto | None:
        """Fetch a vehicle's photo, or None when it has none."""
        try:
            async with self._get(f"{API_PATH}/vehicles/{vehicle_id}/photo") as response:
                if response.status == HTTPStatus.NOT_FOUND:
                    return None
                _raise_for_status(response)
                return RydexPhoto(
                    content=await response.read(),
                    content_type=response.headers.get("Content-Type", "").split(";")[0],
                )
        except (aiohttp.ClientError, TimeoutError) as err:
            raise RydexConnectionError(str(err)) from err

    def _get(self, path: str) -> Any:
        return self._session.get(
            f"{self._url}{path}",
            headers={"Authorization": f"Bearer {self._token}"},
            timeout=REQUEST_TIMEOUT,
        )


def _raise_for_status(response: aiohttp.ClientResponse) -> None:
    if response.status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN):
        raise RydexAuthError("Token rejected")
    if response.status >= HTTPStatus.BAD_REQUEST:
        raise RydexConnectionError(f"Unexpected status {response.status}")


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
                photo_version=item.get("photoVersion"),
                figures=_parse_figures(item.get("figures") or {}),
                reminders=tuple(
                    _parse_reminder(reminder) for reminder in item.get("reminders") or ()
                ),
            )
    except (KeyError, TypeError, AttributeError, ValueError) as err:
        raise RydexConnectionError("Invalid vehicle data") from err

    return RydexSummary(
        api_version=api_version,
        vehicles=vehicles,
        due_list_count=data.get("dueListCount"),
    )


def _parse_figures(data: dict[str, Any]) -> RydexFigures:
    return RydexFigures(
        running_cost_this_year=data.get("runningCostThisYear"),
        cost_per_km_this_year=data.get("costPerKmThisYear"),
        consumption=data.get("consumptionLitresPer100Km"),
        total_cost_of_ownership=data.get("totalCostOfOwnership"),
    )


def _parse_reminder(data: dict[str, Any]) -> RydexReminder:
    return RydexReminder(
        key=data["key"],
        kind=data["kind"],
        status=data["status"],
        service_type=data.get("serviceType"),
        custom_service_type=data.get("customServiceType"),
        custom_field_name=data.get("customFieldName"),
        due_date=_parse_date(data.get("dueDate")),
        due_odometer=data.get("dueOdometer"),
        days_left=data.get("daysLeft"),
        km_left=data.get("kmLeft"),
        grace_until=_parse_date(data.get("graceUntil")),
    )


def _parse_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None
