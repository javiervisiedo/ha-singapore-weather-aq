"""Constants for the Singapore Weather & Air Quality (data.gov.sg) integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "sg_weather_aq"
MANUFACTURER = "NEA / data.gov.sg"
ATTRIBUTION = "Data provided by National Environment Agency (NEA) via data.gov.sg"

API_BASE_URL = "https://api-open.data.gov.sg/v2/real-time/api"

# Endpoints
EP_TWO_HR_FORECAST = "two-hr-forecast"
EP_TWENTY_FOUR_HR_FORECAST = "twenty-four-hr-forecast"
EP_FOUR_DAY_OUTLOOK = "four-day-outlook"
EP_AIR_TEMPERATURE = "air-temperature"
EP_RELATIVE_HUMIDITY = "relative-humidity"
EP_RAINFALL = "rainfall"
EP_WIND_SPEED = "wind-speed"
EP_WIND_DIRECTION = "wind-direction"
EP_PM25 = "pm25"
EP_PSI = "psi"
EP_UV = "uv"

# Config keys
CONF_API_KEY = "api_key"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_AREA = "area"
CONF_REGION = "region"

# Defaults
DEFAULT_NAME = "Singapore"
DEFAULT_LATITUDE = 1.3521
DEFAULT_LONGITUDE = 103.8198
DEFAULT_SCAN_INTERVAL_MINUTES = 15
MIN_SCAN_INTERVAL_MINUTES = 5
MAX_SCAN_INTERVAL_MINUTES = 60

# Cache TTLs for slower-updating endpoints (avoids hitting data.gov.sg rate limits)
TTL_TWO_HR_FORECAST = timedelta(minutes=30)
TTL_SLOW_ENDPOINTS = timedelta(minutes=60)

# Request pacing when no API key is configured (seconds between sequential requests)
UNAUTHENTICATED_REQUEST_DELAY = 0.6
AUTHENTICATED_REQUEST_DELAY = 0.1
REQUEST_TIMEOUT_SECONDS = 15

# NEA forecast code -> Home Assistant weather condition
# Night-aware codes are adjusted to clear-night / partlycloudy when sun is down
NEA_CODE_TO_HA_CONDITION: dict[str, str] = {
    "FA": "sunny",
    "FD": "sunny",
    "FN": "clear-night",
    "FW": "sunny",
    "PC": "partlycloudy",
    "PN": "partlycloudy",
    "CL": "cloudy",
    "BR": "fog",
    "FG": "fog",
    "HZ": "fog",
    "LH": "fog",
    "LR": "rainy",
    "LS": "rainy",
    "PS": "rainy",
    "RA": "rainy",
    "SH": "rainy",
    "SR": "rainy",
    "HR": "pouring",
    "HS": "pouring",
    "HT": "lightning-rainy",
    "TL": "lightning-rainy",
    "HG": "lightning-rainy",
    "WD": "windy",
    "WF": "windy",
    "WR": "windy-variant",
    "WS": "windy-variant",
}

# NEA 2-hour text description -> Home Assistant weather condition (lowercased)
NEA_TEXT_TO_HA_CONDITION: dict[str, str] = {
    "fair": "sunny",
    "fair (day)": "sunny",
    "fair (night)": "clear-night",
    "fair and warm": "sunny",
    "fair & warm": "sunny",
    "partly cloudy": "partlycloudy",
    "partly cloudy (day)": "partlycloudy",
    "partly cloudy (night)": "partlycloudy",
    "cloudy": "cloudy",
    "hazy": "fog",
    "slightly hazy": "fog",
    "mist": "fog",
    "fog": "fog",
    "windy": "windy",
    "light rain": "rainy",
    "moderate rain": "rainy",
    "passing showers": "rainy",
    "light showers": "rainy",
    "showers": "rainy",
    "heavy rain": "pouring",
    "heavy showers": "pouring",
    "thundery showers": "lightning-rainy",
    "heavy thundery showers": "lightning-rainy",
    "heavy thundery showers with gusty winds": "lightning-rainy",
}

# Compass cardinal -> degrees (used for 24h / 4-day forecast wind direction)
COMPASS_TO_DEGREES: dict[str, float] = {
    "N": 0.0,
    "NNE": 22.5,
    "NE": 45.0,
    "ENE": 67.5,
    "E": 90.0,
    "ESE": 112.5,
    "SE": 135.0,
    "SSE": 157.5,
    "S": 180.0,
    "SSW": 202.5,
    "SW": 225.0,
    "WSW": 247.5,
    "W": 270.0,
    "WNW": 292.5,
    "NW": 315.0,
    "NNW": 337.5,
    "VARIABLE": 0.0,
}

REGIONS = ("north", "south", "east", "west", "central")
