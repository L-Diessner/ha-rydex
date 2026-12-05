"""Constants for the Rydex integration."""

from datetime import timedelta

DOMAIN = "rydex"

SUPPORTED_API_VERSION = 1
UPDATE_INTERVAL = timedelta(minutes=15)
ISSUE_UNSUPPORTED_API_VERSION = "unsupported_api_version"
