"""Async API client and data parsers for Singapore data.gov.sg v2 real-time APIs."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
import math
from typing import Any

import aiohttp

from .const import (
    API_BASE_URL,
    AUTHENTICATED_REQUEST_DELAY,
    COMPASS_TO_DEGREES,
    NEA_CODE_TO_HA_CONDITION,
    NEA_TEXT_TO_HA_CONDITION,
    REQUEST_TIMEOUT_SECONDS,
    UNAUTHENTICATED_REQUEST_DELAY,
)

_LOGGER = logging.getLogger(__name__)


class SgApiError(Exception):
    """Base error for data.gov.sg API requests."""


class SgRateLimitError(SgApiError):
    """Raised when data.gov.sg returns HTTP 429 Too Many Requests."""


@dataclass(slots=True)
class StationReading:
    """A single nearest-station observation."""

    value: float | None
    station_id: str | None = None
    station_name: str | None = None
    distance_km: float | None = None
    timestamp: str | None = None


@dataclass(slots=True)
class AirQualityReadings:
    """Regional PSI and PM2.5 air quality readings."""

    region: str | None = None
    pm25_1h: float | None = None
    pm25_24h: float | None = None
    pm10_24h: float | None = None
    psi_24h: float | None = None
    o3_8h_max: float | None = None
    co_8h_max: float | None = None
    so2_24h: float | None = None
    no2_1h_max: float | None = None
    pm25_timestamp: str | None = None
    psi_timestamp: str | None = None


@dataclass(slots=True)
class ForecastPeriod:
    """A 24-hour forecast period or 4-day daily forecast item."""

    datetime: str
    condition: str | None
    native_text: str | None = None
    native_code: str | None = None
    summary: str | None = None
    temp_high: float | None = None
    temp_low: float | None = None
    humidity_high: float | None = None
    humidity_low: float | None = None
    wind_speed_kmh: float | None = None
    wind_bearing: float | None = None
    period_text: str | None = None


@dataclass(slots=True)
class SgWeatherAqData:
    """Aggregated weather and air quality snapshot for a Singapore location."""

    area: str | None = None
    region: str | None = None
    condition: str | None = None
    two_hour_forecast: str | None = None
    two_hour_valid_period: str | None = None
    twenty_four_hour_forecast: str | None = None
    twenty_four_hour_valid_period: str | None = None
    temperature: StationReading = field(default_factory=lambda: StationReading(None))
    humidity: StationReading = field(default_factory=lambda: StationReading(None))
    rainfall: StationReading = field(default_factory=lambda: StationReading(None))
    wind_speed: StationReading = field(default_factory=lambda: StationReading(None))
    wind_direction: StationReading = field(default_factory=lambda: StationReading(None))
    uv_index: float | None = None
    uv_timestamp: str | None = None
    air_quality: AirQualityReadings = field(default_factory=AirQualityReadings)
    hourly_forecast: list[ForecastPeriod] = field(default_factory=list)
    daily_forecast: list[ForecastPeriod] = field(default_factory=list)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great-circle distance in kilometers between two WGS84 coordinates."""
    radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    return 2 * radius_km * math.asin(math.sqrt(a))


def map_nea_condition(
    text: str | None = None,
    code: str | None = None,
    *,
    is_night: bool = False,
) -> str | None:
    """Map an NEA forecast text or code to a Home Assistant weather condition."""
    condition: str | None = None
    if code:
        condition = NEA_CODE_TO_HA_CONDITION.get(code.strip().upper())
    if condition is None and text:
        normalized = text.strip().lower()
        condition = NEA_TEXT_TO_HA_CONDITION.get(normalized)
        if condition is None:
            if "thunder" in normalized:
                condition = "lightning-rainy"
            elif "heavy" in normalized and ("rain" in normalized or "shower" in normalized):
                condition = "pouring"
            elif "rain" in normalized or "shower" in normalized:
                condition = "rainy"
            elif "haze" in normalized or "hazy" in normalized or "fog" in normalized or "mist" in normalized:
                condition = "fog"
            elif "wind" in normalized:
                condition = "windy"
            elif "partly cloudy" in normalized:
                condition = "partlycloudy"
            elif "cloudy" in normalized:
                condition = "cloudy"
            elif "fair" in normalized or "sunny" in normalized:
                condition = "clear-night" if "night" in normalized else "sunny"

    if is_night and condition == "sunny":
        return "clear-night"
    return condition


def classify_psi_band(psi: float | None) -> str | None:
    """Return NEA official PSI air quality descriptor."""
    if psi is None:
        return None
    if psi <= 50:
        return "Good"
    if psi <= 100:
        return "Moderate"
    if psi <= 200:
        return "Unhealthy"
    if psi <= 300:
        return "Very Unhealthy"
    return "Hazardous"


def classify_pm25_band(pm25: float | None) -> str | None:
    """Return NEA official 1-hour PM2.5 band descriptor."""
    if pm25 is None:
        return None
    if pm25 <= 55:
        return "Normal"
    if pm25 <= 150:
        return "Elevated"
    if pm25 <= 250:
        return "High"
    return "Very High"


def classify_uv_band(uv: float | None) -> str | None:
    """Return NEA / WHO UV Index descriptor."""
    if uv is None:
        return None
    if uv <= 2:
        return "Low"
    if uv <= 5:
        return "Moderate"
    if uv <= 7:
        return "High"
    if uv <= 10:
        return "Very High"
    return "Extreme"


def parse_nearest_station_reading(
    payload: dict[str, Any] | None,
    latitude: float,
    longitude: float,
) -> StationReading:
    """Extract the reading from the nearest reporting station."""
    if not payload:
        return StationReading(None)

    data = payload.get("data") or {}
    stations = data.get("stations") or []
    readings = data.get("readings") or []
    if not stations or not readings:
        return StationReading(None)

    latest = readings[0]
    timestamp = latest.get("timestamp")
    values_by_id: dict[str, float] = {}
    for item in latest.get("data") or []:
        sid = item.get("stationId")
        val = item.get("value")
        if sid is not None and isinstance(val, (int, float)):
            values_by_id[str(sid)] = float(val)

    best: StationReading | None = None
    for station in stations:
        sid = str(station.get("id", ""))
        if sid not in values_by_id:
            continue
        loc = station.get("location") or {}
        s_lat = loc.get("latitude")
        s_lon = loc.get("longitude")
        if not isinstance(s_lat, (int, float)) or not isinstance(s_lon, (int, float)):
            continue
        dist = haversine_km(latitude, longitude, float(s_lat), float(s_lon))
        if best is None or (best.distance_km is not None and dist < best.distance_km):
            best = StationReading(
                value=values_by_id[sid],
                station_id=sid,
                station_name=station.get("name"),
                distance_km=round(dist, 2),
                timestamp=timestamp,
            )

    return best if best is not None else StationReading(None, timestamp=timestamp)


def parse_two_hr_forecast(
    payload: dict[str, Any] | None,
    latitude: float,
    longitude: float,
    preferred_area: str | None = None,
) -> tuple[str | None, str | None, str | None]:
    """Return (area_name, forecast_text, valid_period_text) for the nearest or preferred area."""
    if not payload:
        return None, None, None

    data = payload.get("data") or {}
    items = data.get("items") or []
    if not items:
        return None, None, None

    latest = items[0]
    valid_period = (latest.get("valid_period") or {}).get("text")
    forecasts = {
        entry.get("area"): entry.get("forecast")
        for entry in (latest.get("forecasts") or [])
        if entry.get("area")
    }

    if preferred_area and preferred_area in forecasts:
        return preferred_area, forecasts[preferred_area], valid_period

    best_area: str | None = None
    best_dist: float | None = None
    for meta in data.get("area_metadata") or []:
        name = meta.get("name")
        if not name or name not in forecasts:
            continue
        loc = meta.get("label_location") or {}
        a_lat = loc.get("latitude")
        a_lon = loc.get("longitude")
        if not isinstance(a_lat, (int, float)) or not isinstance(a_lon, (int, float)):
            continue
        dist = haversine_km(latitude, longitude, float(a_lat), float(a_lon))
        if best_dist is None or dist < best_dist:
            best_dist = dist
            best_area = name

    if best_area is None:
        return None, None, valid_period
    return best_area, forecasts.get(best_area), valid_period


def find_nearest_region(
    region_metadata: list[dict[str, Any]] | None,
    latitude: float,
    longitude: float,
    preferred_region: str | None = None,
) -> str:
    """Resolve the nearest Singapore region (north/south/east/west/central)."""
    if preferred_region:
        return preferred_region.lower()

    best_region = "central"
    best_dist: float | None = None
    for meta in region_metadata or []:
        name = meta.get("name")
        if not name or name == "national":
            continue
        loc = meta.get("labelLocation") or meta.get("label_location") or {}
        r_lat = loc.get("latitude")
        r_lon = loc.get("longitude")
        if not isinstance(r_lat, (int, float)) or not isinstance(r_lon, (int, float)):
            continue
        dist = haversine_km(latitude, longitude, float(r_lat), float(r_lon))
        if best_dist is None or dist < best_dist:
            best_dist = dist
            best_region = str(name).lower()

    return best_region


def parse_air_quality(
    pm25_payload: dict[str, Any] | None,
    psi_payload: dict[str, Any] | None,
    latitude: float,
    longitude: float,
    preferred_region: str | None = None,
) -> AirQualityReadings:
    """Parse regional PM2.5 and PSI readings for the nearest or preferred region."""
    pm25_data = (pm25_payload or {}).get("data") or {}
    psi_data = (psi_payload or {}).get("data") or {}

    region_meta = psi_data.get("regionMetadata") or pm25_data.get("regionMetadata")
    region = find_nearest_region(region_meta, latitude, longitude, preferred_region)

    aq = AirQualityReadings(region=region)

    pm25_items = pm25_data.get("items") or []
    if pm25_items:
        latest_pm25 = pm25_items[0]
        aq.pm25_timestamp = latest_pm25.get("timestamp")
        one_hr = (latest_pm25.get("readings") or {}).get("pm25_one_hourly") or {}
        val = one_hr.get(region)
        if isinstance(val, (int, float)):
            aq.pm25_1h = float(val)

    psi_items = psi_data.get("items") or []
    if psi_items:
        latest_psi = psi_items[0]
        aq.psi_timestamp = latest_psi.get("timestamp")
        readings = latest_psi.get("readings") or {}

        def _get_metric(key: str) -> float | None:
            metric = readings.get(key) or {}
            v = metric.get(region)
            return float(v) if isinstance(v, (int, float)) else None

        aq.psi_24h = _get_metric("psi_twenty_four_hourly")
        aq.pm25_24h = _get_metric("pm25_twenty_four_hourly")
        aq.pm10_24h = _get_metric("pm10_twenty_four_hourly")
        aq.o3_8h_max = _get_metric("o3_eight_hour_max")
        aq.co_8h_max = _get_metric("co_eight_hour_max")
        aq.so2_24h = _get_metric("so2_twenty_four_hourly")
        aq.no2_1h_max = _get_metric("no2_one_hour_max")

    return aq


def parse_uv_index(payload: dict[str, Any] | None) -> tuple[float | None, str | None]:
    """Extract the most recent hourly UV index value and timestamp."""
    if not payload:
        return None, None
    records = (payload.get("data") or {}).get("records") or []
    if not records:
        return None, None
    index_list = records[0].get("index") or []
    if not index_list:
        return None, None
    latest = index_list[0]
    val = latest.get("value")
    return (float(val) if isinstance(val, (int, float)) else None), latest.get("hour")


def parse_twenty_four_hr_forecast(
    payload: dict[str, Any] | None,
    region: str,
) -> tuple[str | None, str | None, list[ForecastPeriod]]:
    """Parse 24-hour general outlook and regional sub-periods."""
    if not payload:
        return None, None, []
    records = (payload.get("data") or {}).get("records") or []
    if not records:
        return None, None, []

    rec = records[0]
    general = rec.get("general") or {}
    general_text = (general.get("forecast") or {}).get("text")
    valid_text = (general.get("validPeriod") or {}).get("text")
    temp = general.get("temperature") or {}
    humidity = general.get("relativeHumidity") or {}
    wind = general.get("wind") or {}
    wind_dir = str(wind.get("direction", "")).upper()
    wind_speed_dict = wind.get("speed") or {}
    wind_speed_avg: float | None = None
    if isinstance(wind_speed_dict.get("low"), (int, float)) and isinstance(
        wind_speed_dict.get("high"), (int, float)
    ):
        wind_speed_avg = round(
            (float(wind_speed_dict["low"]) + float(wind_speed_dict["high"])) / 2, 1
        )

    periods_out: list[ForecastPeriod] = []
    for period in rec.get("periods") or []:
        tp = period.get("timePeriod") or {}
        start = tp.get("start")
        if not start:
            continue
        reg_fc = (period.get("regions") or {}).get(region) or {}
        code = reg_fc.get("code")
        text = reg_fc.get("text")
        periods_out.append(
            ForecastPeriod(
                datetime=start,
                condition=map_nea_condition(text=text, code=code),
                native_text=text,
                native_code=code,
                temp_high=float(temp["high"]) if isinstance(temp.get("high"), (int, float)) else None,
                temp_low=float(temp["low"]) if isinstance(temp.get("low"), (int, float)) else None,
                humidity_high=float(humidity["high"]) if isinstance(humidity.get("high"), (int, float)) else None,
                humidity_low=float(humidity["low"]) if isinstance(humidity.get("low"), (int, float)) else None,
                wind_speed_kmh=wind_speed_avg,
                wind_bearing=COMPASS_TO_DEGREES.get(wind_dir),
                period_text=tp.get("text"),
            )
        )

    return general_text, valid_text, periods_out


def parse_four_day_outlook(payload: dict[str, Any] | None) -> list[ForecastPeriod]:
    """Parse 4-day daily weather outlook."""
    if not payload:
        return []
    records = (payload.get("data") or {}).get("records") or []
    if not records:
        return []

    out: list[ForecastPeriod] = []
    for item in records[0].get("forecasts") or []:
        ts = item.get("timestamp")
        if not ts:
            continue
        fc = item.get("forecast") or {}
        temp = item.get("temperature") or {}
        humidity = item.get("relativeHumidity") or {}
        wind = item.get("wind") or {}
        wind_dir = str(wind.get("direction", "")).upper()
        wind_speed_dict = wind.get("speed") or {}
        wind_speed_avg: float | None = None
        if isinstance(wind_speed_dict.get("low"), (int, float)) and isinstance(
            wind_speed_dict.get("high"), (int, float)
        ):
            wind_speed_avg = round(
                (float(wind_speed_dict["low"]) + float(wind_speed_dict["high"])) / 2, 1
            )
        out.append(
            ForecastPeriod(
                datetime=ts,
                condition=map_nea_condition(text=fc.get("text"), code=fc.get("code")),
                native_text=fc.get("text"),
                native_code=fc.get("code"),
                summary=fc.get("summary"),
                temp_high=float(temp["high"]) if isinstance(temp.get("high"), (int, float)) else None,
                temp_low=float(temp["low"]) if isinstance(temp.get("low"), (int, float)) else None,
                humidity_high=float(humidity["high"]) if isinstance(humidity.get("high"), (int, float)) else None,
                humidity_low=float(humidity["low"]) if isinstance(humidity.get("low"), (int, float)) else None,
                wind_speed_kmh=wind_speed_avg,
                wind_bearing=COMPASS_TO_DEGREES.get(wind_dir),
            )
        )
    return out


class SgDataGovClient:
    """Async HTTP client for data.gov.sg v2 real-time endpoints."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        api_key: str | None = None,
    ) -> None:
        self._session = session
        self._api_key = api_key.strip() if api_key else None
        self._request_delay = (
            AUTHENTICATED_REQUEST_DELAY
            if self._api_key
            else UNAUTHENTICATED_REQUEST_DELAY
        )
        self._lock = asyncio.Lock()

    async def fetch_endpoint(self, endpoint: str) -> dict[str, Any]:
        """Fetch a single data.gov.sg v2 real-time endpoint with pacing."""
        url = f"{API_BASE_URL}/{endpoint}"
        headers: dict[str, str] = {"Accept": "application/json"}
        if self._api_key:
            headers["x-api-key"] = self._api_key

        async with self._lock:
            try:
                async with self._session.get(
                    url,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS),
                ) as resp:
                    if resp.status == 429:
                        raise SgRateLimitError(
                            f"Rate limited (HTTP 429) on endpoint '{endpoint}'"
                        )
                    if resp.status >= 400:
                        raise SgApiError(
                            f"HTTP {resp.status} fetching '{endpoint}'"
                        )
                    payload = await resp.json()
                    if not isinstance(payload, dict) or payload.get("code") not in (0, None):
                        raise SgApiError(
                            f"Unexpected response for '{endpoint}': {payload.get('errorMsg') if isinstance(payload, dict) else 'non-JSON'}"
                        )
                    return payload
            except (aiohttp.ClientError, TimeoutError) as err:
                raise SgApiError(f"Connection error on '{endpoint}': {err}") from err
            finally:
                if self._request_delay > 0:
                    await asyncio.sleep(self._request_delay)
