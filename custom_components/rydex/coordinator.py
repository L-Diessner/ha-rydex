"""Data update coordinator for Rydex."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    RydexApiClient,
    RydexApiVersionError,
    RydexAuthError,
    RydexConnectionError,
    RydexSummary,
)
from .const import (
    DOMAIN,
    ISSUE_UNSUPPORTED_API_VERSION,
    SUPPORTED_API_VERSION,
    UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

type RydexConfigEntry = ConfigEntry[RydexCoordinator]


class RydexCoordinator(DataUpdateCoordinator[RydexSummary]):
    """Polls the Rydex summary."""

    config_entry: RydexConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: RydexConfigEntry, client: RydexApiClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client
        self._issue_id = f"{ISSUE_UNSUPPORTED_API_VERSION}_{entry.entry_id}"

    async def _async_update_data(self) -> RydexSummary:
        try:
            summary = await self.client.async_get_summary()
        except RydexAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except RydexApiVersionError as err:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key=ISSUE_UNSUPPORTED_API_VERSION,
                translation_placeholders={
                    "api_version": str(err.api_version),
                    "supported": str(SUPPORTED_API_VERSION),
                },
            )
            raise UpdateFailed(str(err)) from err
        except RydexConnectionError as err:
            raise UpdateFailed(str(err)) from err

        ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)
        return summary
