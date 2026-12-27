"""The Rydex integration."""

from __future__ import annotations

from homeassistant.const import CONF_API_TOKEN, CONF_URL, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import RydexApiClient
from .const import DOMAIN
from .coordinator import RydexConfigEntry, RydexCoordinator

PLATFORMS = [Platform.IMAGE, Platform.SENSOR]


def _vehicle_id(entry: RydexConfigEntry, device: dr.DeviceEntry) -> str | None:
    prefix = f"{entry.entry_id}_"
    for domain, identifier in device.identifiers:
        if domain == DOMAIN and identifier.startswith(prefix):
            return identifier.removeprefix(prefix)
    return None


async def async_setup_entry(hass: HomeAssistant, entry: RydexConfigEntry) -> bool:
    """Set up Rydex from a config entry."""
    client = RydexApiClient(
        async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_API_TOKEN]
    )
    coordinator = RydexCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    @callback
    def _remove_stale_devices() -> None:
        registry = dr.async_get(hass)
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            vehicle_id = _vehicle_id(entry, device)
            if vehicle_id is not None and vehicle_id not in coordinator.data.vehicles:
                registry.async_remove_device(device.id)

    _remove_stale_devices()
    entry.async_on_unload(coordinator.async_add_listener(_remove_stale_devices))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RydexConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: RydexConfigEntry, device_entry: dr.DeviceEntry
) -> bool:
    """Allow removing a device only once its vehicle is gone from Rydex."""
    vehicle_id = _vehicle_id(entry, device_entry)
    if vehicle_id is None:
        return False
    return vehicle_id not in entry.runtime_data.data.vehicles
