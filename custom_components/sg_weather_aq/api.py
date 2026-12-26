"""Async API client and data parsers for Singapore data.gov.sg v2 real-time APIs."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
import math
import time
from typing import Any

import aiohttp

from .const import (
    API_BASE_URL,
    COMPASS_TO_DEGREES,
    NEA_CODE_TO_HA_CONDITION,
    NEA_TEXT_TO_HA_CONDITION,
    RATE_LIMIT_MAX_AUTH,
    RATE_LIMIT_MAX_UNAUTH,
    RATE_LIMIT_RETRY_DEFAULT_SECONDS,
    RATE_LIMIT_RETRY_MAX_SECONDS,
    RATE_LIMIT_WINDOW_SECONDS,
    RECENT_RESPONSE_TTL_SECONDS,
    REQUEST_TIMEOUT_SECONDS,
)

_LOGGER = logging.getLogger(__name__)

SGT_TZ = timezone(timedelta(hours=8))


class SgApiError(Exception):
    """Base error for data.gov.sg API requests."""


class SgAuthError(SgApiError):
    """Raised when data.gov.sg rejects the API key (HTTP 401/403)."""


class SgRateLimitError(SgApiError):
    """Raised when data.gov.sg returns HTTP 429 Too Many Requests."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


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
    end_datetime: str | None = None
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
    reference_time: datetime | None = None

    @property
    def dew_point(self) -> float | None:
        """Return computed dew point in Celsius."""
        return compute_dew_point_c(self.temperature.value, self.humidity.value)

    @property
    def apparent_temperature(self) -> float | None:
        """Return computed Steadman apparent temperature ('feels like') in Celsius."""
        return compute_apparent_temperature_c(
            self.temperature.value,
            self.humidity.value,
            self.wind_speed.value,
        )


def compute_dew_point_c(
    temp_c: float | None, humidity_pct: float | None
) -> float | None:
    """Compute dew point (°C) using the Magnus-Tetens approximation."""
    if temp_c is None or humidity_pct is None or humidity_pct <= 0:
        return None
    rh = max(1.0, min(100.0, float(humidity_pct)))
    a = 17.625
    b = 243.04
    gamma = math.log(rh / 100.0) + (a * temp_c) / (b + temp_c)
    return round((b * gamma) / (a - gamma), 1)


def compute_apparent_temperature_c(
    temp_c: float | None,
    humidity_pct: float | None,
    wind_speed_knots: float | None = None,
) -> float | None:
    """Compute Australian BoM / Steadman apparent temperature (°C)."""
    if temp_c is None or humidity_pct is None or humidity_pct <= 0:
        return None
    rh = max(1.0, min(100.0, float(humidity_pct)))
    v_ms = (
        float(wind_speed_knots) * 0.514444
        if wind_speed_knots is not None and wind_speed_knots >= 0
        else 0.0
    )
    vapor_pressure_hpa = (rh / 100.0) * 6.105 * math.exp(
        (17.27 * temp_c) / (237.7 + temp_c)
    )
    return round(temp_c + 0.33 * vapor_pressure_hpa - 0.70 * v_ms - 4.00, 1)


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


def parse_iso_datetime(raw: str | None) -> datetime | None:
    """Parse an ISO 8601 date or datetime string into an aware datetime."""
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        text = f"{text}T00:00:00+08:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=SGT_TZ)
    return parsed


def _pick_latest(
    items: list[dict[str, Any]],
    timestamp_keys: tuple[str, ...] = (
        "hour",
        "timestamp",
        "updatedTimestamp",
        "update_timestamp",
        "date",
    ),
) -> dict[str, Any]:
    """Return the dict with the newest parseable ISO timestamp, or items[0]."""
    best_item = items[0]
    best_ts: datetime | None = None

    for item in items:
        if not isinstance(item, dict):
            continue
        item_ts: datetime | None = None
        for key in timestamp_keys:
            item_ts = parse_iso_datetime(item.get(key))
            if item_ts is not None:
                break
        if item_ts is not None and (best_ts is None or item_ts > best_ts):
            best_ts = item_ts
            best_item = item

    return best_item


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
            elif "heavy" in normalized and (
                "rain" in normalized or "shower" in normalized
            ):
                condition = "pouring"
            elif (
                "rain" in normalized
                or "shower" in normalized
                or "drizzle" in normalized
            ):
                condition = "rainy"
            elif (
                "haze" in normalized
                or "hazy" in normalized
                or "fog" in normalized
                or "mist" in normalized
            ):
                condition = "fog"
            elif "wind" in normalized:
                condition = "windy"
            elif "partly cloudy" in normalized:
                condition = "partlycloudy"
            elif "cloudy" in normalized or "overcast" in normalized:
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

    latest = _pick_latest(readings, ("timestamp",))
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


def extract_two_hr_areas(payload: dict[str, Any] | None) -> list[str]:
    """Return sorted planning area names from a two-hr-forecast payload."""
    if not payload:
        return []
    data = payload.get("data") or {}
    names = {
        str(meta["name"])
        for meta in (data.get("area_metadata") or [])
        if isinstance(meta, dict) and meta.get("name")
    }
    if not names:
        items = data.get("items") or []
        if items:
            latest = _pick_latest(items, ("update_timestamp", "timestamp"))
            names = {
                str(entry["area"])
                for entry in (latest.get("forecasts") or [])
                if isinstance(entry, dict) and entry.get("area")
            }
    return sorted(names)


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

    latest = _pick_latest(items, ("update_timestamp", "timestamp"))
    valid_period = (latest.get("valid_period") or {}).get("text")
    forecasts = {
        entry.get("area"): entry.get("forecast")
        for entry in (latest.get("forecasts") or [])
        if isinstance(entry, dict) and entry.get("area")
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
        latest_pm25 = _pick_latest(pm25_items, ("timestamp", "updatedTimestamp"))
        aq.pm25_timestamp = latest_pm25.get("timestamp")
        one_hr = (latest_pm25.get("readings") or {}).get("pm25_one_hourly") or {}
        val = one_hr.get(region)
        if isinstance(val, (int, float)):
            aq.pm25_1h = float(val)

    psi_items = psi_data.get("items") or []
    if psi_items:
        latest_psi = _pick_latest(psi_items, ("timestamp", "updatedTimestamp"))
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

    latest_rec = _pick_latest(records, ("timestamp", "updatedTimestamp", "date"))
    index_list = latest_rec.get("index") or []
    if not index_list:
        return None, None

    latest_entry = _pick_latest(index_list, ("hour", "timestamp"))
    val = latest_entry.get("value")
    ts = latest_entry.get("hour") or latest_entry.get("timestamp")
    return (float(val) if isinstance(val, (int, float)) else None), ts


def parse_twenty_four_hr_forecast(
    payload: dict[str, Any] | None,
    region: str,
    *,
    now: datetime | None = None,
) -> tuple[str | None, str | None, list[ForecastPeriod]]:
    """Parse 24-hour general outlook and regional sub-periods."""
    if not payload:
        return None, None, []
    records = (payload.get("data") or {}).get("records") or []
    if not records:
        return None, None, []

    rec = _pick_latest(records, ("updatedTimestamp", "timestamp", "date"))
    general = rec.get("general") or {}
    gen_fc = general.get("forecast")
    if isinstance(gen_fc, dict):
        general_text = gen_fc.get("text")
    elif isinstance(gen_fc, str):
        general_text = gen_fc
    else:
        general_text = None

    valid_period_obj = general.get("validPeriod") or general.get("valid_period") or {}
    valid_text = (
        valid_period_obj.get("text") if isinstance(valid_period_obj, dict) else None
    )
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
        if not isinstance(period, dict):
            continue
        tp = (
            period.get("timePeriod")
            or period.get("time")
            or period.get("validPeriod")
            or {}
        )
        if not isinstance(tp, dict):
            continue
        start = tp.get("start")
        if not start:
            continue

        end_str = tp.get("end")
        if now is not None:
            end_dt = parse_iso_datetime(end_str)
            if end_dt is not None and end_dt <= now:
                continue

        start_dt = parse_iso_datetime(start)
        is_night = False
        if start_dt is not None:
            sgt_hour = start_dt.astimezone(SGT_TZ).hour
            is_night = sgt_hour < 7 or sgt_hour >= 19

        reg_fc = (period.get("regions") or {}).get(region)
        if isinstance(reg_fc, dict):
            code = reg_fc.get("code")
            text = reg_fc.get("text") or reg_fc.get("forecast")
        elif isinstance(reg_fc, str):
            code = None
            text = reg_fc
        else:
            code = None
            text = None

        periods_out.append(
            ForecastPeriod(
                datetime=start,
                end_datetime=end_str if isinstance(end_str, str) else None,
                condition=map_nea_condition(text=text, code=code, is_night=is_night),
                native_text=text,
                native_code=code,
                temp_high=(
                    float(temp["high"])
                    if isinstance(temp.get("high"), (int, float))
                    else None
                ),
                temp_low=(
                    float(temp["low"])
                    if isinstance(temp.get("low"), (int, float))
                    else None
                ),
                humidity_high=(
                    float(humidity["high"])
                    if isinstance(humidity.get("high"), (int, float))
                    else None
                ),
                humidity_low=(
                    float(humidity["low"])
                    if isinstance(humidity.get("low"), (int, float))
                    else None
                ),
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

    latest_rec = _pick_latest(records, ("updatedTimestamp", "timestamp", "date"))
    out: list[ForecastPeriod] = []
    for item in latest_rec.get("forecasts") or []:
        if not isinstance(item, dict):
            continue
        raw_dt = item.get("timestamp") or item.get("date")
        if not raw_dt or not isinstance(raw_dt, str):
            continue
        raw_dt = raw_dt.strip()
        if len(raw_dt) == 10 and raw_dt[4] == "-" and raw_dt[7] == "-":
            raw_dt = f"{raw_dt}T00:00:00+08:00"

        fc = item.get("forecast")
        if isinstance(fc, dict):
            code = fc.get("code")
            text = fc.get("text")
            summary = fc.get("summary") or item.get("summary")
        elif isinstance(fc, str):
            code = None
            text = fc
            summary = item.get("summary")
        else:
            code = None
            text = None
            summary = item.get("summary")

        condition = (
            map_nea_condition(code=code)
            or map_nea_condition(text=summary)
            or map_nea_condition(text=text)
        )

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
                datetime=raw_dt,
                condition=condition,
                native_text=text,
                native_code=code,
                summary=summary,
                temp_high=(
                    float(temp["high"])
                    if isinstance(temp.get("high"), (int, float))
                    else None
                ),
                temp_low=(
                    float(temp["low"])
                    if isinstance(temp.get("low"), (int, float))
                    else None
                ),
                humidity_high=(
                    float(humidity["high"])
                    if isinstance(humidity.get("high"), (int, float))
                    else None
                ),
                humidity_low=(
                    float(humidity["low"])
                    if isinstance(humidity.get("low"), (int, float))
                    else None
                ),
                wind_speed_kmh=wind_speed_avg,
                wind_bearing=COMPASS_TO_DEGREES.get(wind_dir),
            )
        )
    return out


class SlidingWindowRateLimiter:
    """Async sliding-window rate limiter using monotonic timestamps."""

    def __init__(
        self,
        max_requests: int,
        window_seconds: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    ) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._clock = clock
        self._sleeper = sleeper
        self._timestamps: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        """Wait only if the sliding window is full, then record a request slot."""
        async with self._lock:
            now = self._clock()
            cutoff = now - self._window_seconds
            while self._timestamps and self._timestamps[0] <= cutoff:
                self._timestamps.popleft()

            if len(self._timestamps) >= self._max_requests:
                wait_time = (self._timestamps[0] + self._window_seconds) - now
                if wait_time > 0:
                    await self._sleeper(wait_time)
                now = self._clock()
                cutoff = now - self._window_seconds
                while self._timestamps and self._timestamps[0] <= cutoff:
                    self._timestamps.popleft()

            self._timestamps.append(now)


def _parse_retry_after(header_value: str | None) -> float | None:
    """Parse a numeric Retry-After header value in seconds."""
    if not header_value:
        return None
    try:
        val = float(header_value.strip())
    except ValueError:
        return None
    return val if val >= 0 else None


class SgDataGovClient:
    """Async HTTP client for data.gov.sg v2 real-time endpoints."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        api_key: str | None = None,
        *,
        rate_limiter: SlidingWindowRateLimiter | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], Awaitable[Any]] = asyncio.sleep,
        recent_ttl_seconds: float = RECENT_RESPONSE_TTL_SECONDS,
    ) -> None:
        self._session = session
        self._api_key = api_key.strip() if api_key else None
        self._clock = clock
        self._sleeper = sleeper
        self._recent_ttl_seconds = recent_ttl_seconds
        self._recent_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._rate_limiter = rate_limiter or SlidingWindowRateLimiter(
            max_requests=(
                RATE_LIMIT_MAX_AUTH if self._api_key else RATE_LIMIT_MAX_UNAUTH
            ),
            window_seconds=RATE_LIMIT_WINDOW_SECONDS,
            clock=clock,
            sleeper=sleeper,
        )

    async def _request_once(self, endpoint: str) -> dict[str, Any]:
        """Execute a single rate-limited HTTP GET against data.gov.sg."""
        url = f"{API_BASE_URL}/{endpoint}"
        headers: dict[str, str] = {"Accept": "application/json"}
        if self._api_key:
            headers["x-api-key"] = self._api_key

        await self._rate_limiter.acquire()

        try:
            async with self._session.get(
                url,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS),
            ) as resp:
                if resp.status in (401, 403):
                    raise SgAuthError(
                        f"Authentication failed (HTTP {resp.status}) on endpoint '{endpoint}'"
                    )
                if resp.status == 429:
                    retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
                    raise SgRateLimitError(
                        f"Rate limited (HTTP 429) on endpoint '{endpoint}'",
                        retry_after=retry_after,
                    )
                if resp.status >= 400:
                    raise SgApiError(f"HTTP {resp.status} fetching '{endpoint}'")

                try:
                    payload = await resp.json(content_type=None)
                except (ValueError, aiohttp.ContentTypeError) as err:
                    raise SgApiError(
                        f"Invalid JSON payload on endpoint '{endpoint}': {err}"
                    ) from err

                if (
                    not isinstance(payload, dict)
                    or payload.get("code") not in (0, 1, None, 200)
                    or bool(payload.get("errorMsg"))
                    or not isinstance(payload.get("data"), dict)
                ):
                    error_msg = (
                        payload.get("errorMsg")
                        if isinstance(payload, dict)
                        else "non-dict payload"
                    )
                    code = payload.get("code") if isinstance(payload, dict) else None
                    raise SgApiError(
                        f"Unexpected response on '{endpoint}' (code={code}): {error_msg}"
                    )
                if self._recent_ttl_seconds > 0:
                    self._recent_cache[endpoint] = (self._clock(), payload)
                return payload
        except (aiohttp.ClientError, TimeoutError) as err:
            raise SgApiError(f"Connection error on '{endpoint}': {err}") from err

    async def fetch_endpoint(self, endpoint: str) -> dict[str, Any]:
        """Fetch an endpoint with short-lived dedup memoization and single 429 retry."""
        if self._recent_ttl_seconds > 0 and endpoint in self._recent_cache:
            cached_at, cached_payload = self._recent_cache[endpoint]
            if (self._clock() - cached_at) <= self._recent_ttl_seconds:
                return cached_payload

        try:
            return await self._request_once(endpoint)
        except SgRateLimitError as err:
            delay = min(
                err.retry_after
                if err.retry_after is not None
                else RATE_LIMIT_RETRY_DEFAULT_SECONDS,
                RATE_LIMIT_RETRY_MAX_SECONDS,
            )
            _LOGGER.debug(
                "HTTP 429 on '%s'; retrying once after %.1fs", endpoint, delay
            )
            await self._sleeper(delay)
            return await self._request_once(endpoint)
