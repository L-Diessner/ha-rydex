"""Config flow for Rydex."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlparse

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_TOKEN, CONF_URL
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    RydexApiClient,
    RydexApiVersionError,
    RydexAuthError,
    RydexConnectionError,
)
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

TOKEN_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _normalize_url(url: str) -> str:
    return url.strip().rstrip("/")


def _is_valid_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.hostname)


class RydexConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Rydex."""

    VERSION = 1

    async def _async_validate(self, url: str, token: str) -> str | None:
        """Return an error key, or None when the credentials work."""
        client = RydexApiClient(async_get_clientsession(self.hass), url, token)
        try:
            await client.async_get_summary()
        except RydexConnectionError:
            return "cannot_connect"
        except RydexAuthError:
            return "invalid_auth"
        except RydexApiVersionError:
            return "unsupported_api_version"
        except Exception:
            _LOGGER.exception("Unexpected exception while validating Rydex")
            return "unknown"
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            url = _normalize_url(user_input[CONF_URL])
            token = user_input[CONF_API_TOKEN].strip()
            if not _is_valid_url(url):
                errors[CONF_URL] = "invalid_url"
            else:
                self._async_abort_entries_match(
                    {CONF_URL: url, CONF_API_TOKEN: token}
                )
                if error := await self._async_validate(url, token):
                    errors["base"] = error
                else:
                    return self.async_create_entry(
                        title=urlparse(url).hostname or url,
                        data={CONF_URL: url, CONF_API_TOKEN: token},
                    )

        suggested = user_input or {}
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_URL): TextSelector(
                            TextSelectorConfig(type=TextSelectorType.URL)
                        ),
                        vol.Required(CONF_API_TOKEN): TOKEN_SELECTOR,
                    }
                ),
                suggested,
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new API token."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_API_TOKEN].strip()
            if error := await self._async_validate(entry.data[CONF_URL], token):
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_TOKEN: token}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_TOKEN): TOKEN_SELECTOR}),
            description_placeholders={"url": entry.data[CONF_URL]},
            errors=errors,
        )
