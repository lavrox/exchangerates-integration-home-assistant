"""Constants for the exchangerates.dev integration."""

import logging

DOMAIN = "exchangerates_dev"
LOGGER = logging.getLogger(__package__)

API_BASE_URL = "https://api.exchangerates.dev"
CLIENT_TIMEOUT = 15  # seconds
PRECISION = 12  # decimal places asked for

CONF_QUOTES = "quotes"
CONF_RATE_TYPE = "rate_type"
CONF_UPDATE_INTERVAL = "update_interval"  # minutes

RATE_TYPE_DAILY = "daily"
RATE_TYPE_LIVE = "live"
RATE_TYPES = [RATE_TYPE_DAILY, RATE_TYPE_LIVE]

DEFAULT_BASE = "USD"
DEFAULT_QUOTES = ["EUR", "GBP", "JPY"]
DEFAULT_RATE_TYPE = RATE_TYPE_DAILY
DEFAULT_UPDATE_INTERVAL = 60  # minutes
MIN_UPDATE_INTERVAL = 5  # minutes
MAX_UPDATE_INTERVAL = 1440  # minutes
