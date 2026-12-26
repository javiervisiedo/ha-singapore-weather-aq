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

# Singapore bounding box (inclusive of outer islands and coastal waters)
SG_LAT_MIN = 1.1
SG_LAT_MAX = 1.55
SG_LON_MIN = 103.5
SG_LON_MAX = 104.5

# Defaults
DEFAULT_NAME = "Singapore"
DEFAULT_LATITUDE = 1.3521
DEFAULT_LONGITUDE = 103.8198
DEFAULT_SCAN_INTERVAL_MINUTES = 15
MIN_SCAN_INTERVAL_MINUTES = 5
MAX_SCAN_INTERVAL_MINUTES = 60

# Cache TTLs for slower-updating endpoints (staggered to avoid burst alignment)
TTL_TWO_HR_FORECAST = timedelta(minutes=30)
TTL_SLOW_ENDPOINTS: dict[str, timedelta] = {
    EP_PM25: timedelta(minutes=55),
    EP_PSI: timedelta(minutes=57),
    EP_UV: timedelta(minutes=59),
    EP_TWENTY_FOUR_HR_FORECAST: timedelta(minutes=61),
    EP_FOUR_DAY_OUTLOOK: timedelta(minutes=63),
}

# Max cache staleness before cached endpoint data is evicted
MAX_AGE_FAST = timedelta(hours=2)
MAX_AGE_TWO_HR = timedelta(hours=3)
MAX_AGE_SLOW = timedelta(hours=6)

# Sliding-window rate limiter parameters (data.gov.sg enforces 6/10s unauth, 12/10s dev key)
RATE_LIMIT_WINDOW_SECONDS = 10.5
RATE_LIMIT_MAX_UNAUTH = 5
RATE_LIMIT_MAX_AUTH = 11
RATE_LIMIT_RETRY_DEFAULT_SECONDS = 5.0
RATE_LIMIT_RETRY_MAX_SECONDS = 12.0
RECENT_RESPONSE_TTL_SECONDS = 30.0
REQUEST_TIMEOUT_SECONDS = 15

# Air quality band options (HA SensorDeviceClass.ENUM)
PSI_BAND_OPTIONS: list[str] = [
    "Good",
    "Moderate",
    "Unhealthy",
    "Very Unhealthy",
    "Hazardous",
]

PM25_BAND_OPTIONS: list[str] = [
    "Normal",
    "Elevated",
    "High",
    "Very High",
]

# NEA forecast code -> Home Assistant weather condition
# Night-aware codes are adjusted to clear-night when sun is down
NEA_CODE_TO_HA_CONDITION: dict[str, str] = {
    "FA": "sunny",
    "FD": "sunny",
    "FN": "clear-night",
    "FW": "sunny",
    "PC": "partlycloudy",
    "PN": "partlycloudy",
    "CL": "cloudy",
    "OC": "cloudy",
    "BR": "fog",
    "FG": "fog",
    "HZ": "fog",
    "LH": "fog",
    "MI": "fog",
    "DR": "rainy",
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
    "TS": "lightning-rainy",
    "STY": "lightning-rainy",
    "HG": "lightning-rainy",
    "WD": "windy",
    "WF": "windy",
    "SW": "windy",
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
    "overcast": "cloudy",
    "hazy": "fog",
    "slightly hazy": "fog",
    "mist": "fog",
    "fog": "fog",
    "windy": "windy",
    "drizzle": "rainy",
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

# Compass cardinal -> degrees (VARIABLE intentionally omitted so it resolves to None)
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
}

REGIONS = ("north", "south", "east", "west", "central")
