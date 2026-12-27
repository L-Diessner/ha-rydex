"""Vehicle photos for Rydex."""

from __future__ import annotations

import asyncio
import logging

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import RydexError
from .coordinator import RydexConfigEntry, RydexCoordinator
from .entity import RydexVehicleEntity, async_add_vehicle_entities

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RydexConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the photo of each vehicle."""
    coordinator = entry.runtime_data
    async_add_vehicle_entities(
        entry,
        async_add_entities,
        lambda vehicle_id: [RydexVehicleImage(hass, coordinator, entry, vehicle_id)],
    )


class RydexVehicleImage(RydexVehicleEntity, ImageEntity):
    """Photo of a vehicle."""

    _attr_name = None

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: RydexCoordinator,
        entry: RydexConfigEntry,
        vehicle_id: str,
    ) -> None:
        RydexVehicleEntity.__init__(self, coordinator, entry, vehicle_id, "photo")
        ImageEntity.__init__(self, hass)
        self._lock = asyncio.Lock()
        self._content: bytes | None = None
        self._content_version: str | None = None
        self._version = self._photo_version
        if self._version is not None:
            self._attr_image_last_updated = dt_util.utcnow()

    @property
    def _photo_version(self) -> str | None:
        return self.vehicle.photo_version if self.vehicle else None

    @property
    def available(self) -> bool:
        return super().available and self._photo_version is not None

    @callback
    def _handle_coordinator_update(self) -> None:
        if (version := self._photo_version) != self._version:
            self._version = version
            if version is not None:
                self._attr_image_last_updated = dt_util.utcnow()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        """Return the photo, downloading it once per photo version."""
        async with self._lock:
            if (version := self._photo_version) is None:
                return None
            if version == self._content_version:
                return self._content
            try:
                photo = await self.coordinator.client.async_get_photo(self._vehicle_id)
            except RydexError as err:
                _LOGGER.debug("Could not get photo of %s: %s", self._vehicle_id, err)
                return None
            # Anything else, such as a proxy's error page, must not stick.
            if (
                photo is None
                or not photo.content
                or not photo.content_type.startswith("image/")
            ):
                return None
            self._attr_content_type = photo.content_type
            self._content = photo.content
            self._content_version = version
            return photo.content
