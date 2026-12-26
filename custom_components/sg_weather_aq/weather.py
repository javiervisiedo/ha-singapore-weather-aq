"""Weather platform for Singapore Weather & Air Quality (data.gov.sg)."""

from __future__ import annotations

from datetime import datetime, timedelta
import math
from typing import Any

from homeassistant.components.weather import (
    Forecast,
    SingleCoordinatorWeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.const import UnitOfSpeed, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import SpeedConverter

from . import SgWeatherAqConfigEntry
from .api import SGT_TZ, ForecastPeriod, map_nea_condition, parse_iso_datetime
from .const import ATTRIBUTION
from .coordinator import SgWeatherAqCoordinator
from .entity import build_device_info

MAX_HOURLY_FORECAST_STEPS = 24


def _interpolate_diurnal_temperature(
    hour_sgt: int, temp_low: float | None, temp_high: float | None
) -> float | None:
    """Smoothly interpolate temperature across the Singapore diurnal cycle.

    Uses a piecewise cosine curve with trough at 05:00 SGT and peak at 14:00 SGT.
    """
    if temp_low is None and temp_high is None:
        return None
    if temp_low is None:
        return temp_high
    if temp_high is None:
        return temp_low

    if 5 <= hour_sgt <= 14:
        phase = (hour_sgt - 5) / 9.0
        fraction = 0.5 * (1.0 - math.cos(math.pi * phase))
    else:
        hours_since_peak = (hour_sgt - 14) % 24
        phase = hours_since_peak / 15.0
        fraction = 0.5 * (1.0 + math.cos(math.pi * phase))

    return round(temp_low + fraction * (temp_high - temp_low), 1)


def _estimate_period_temperature(item: ForecastPeriod) -> float | None:
    """Estimate temperature for a single ForecastPeriod from its SGT start hour."""
    start_dt = parse_iso_datetime(item.datetime)
    if start_dt is not None:
        return _interpolate_diurnal_temperature(
            start_dt.astimezone(SGT_TZ).hour, item.temp_low, item.temp_high
        )
    if item.temp_low is not None and item.temp_high is not None:
        return round((item.temp_low + item.temp_high) / 2, 1)
    return item.temp_high if item.temp_high is not None else item.temp_low


def _resolve_slot_condition(
    period: ForecastPeriod, *, is_night: bool
) -> str | None:
    """Re-evaluate condition for an hourly slot with day/night awareness."""
    if period.native_text or period.native_code:
        mapped = map_nea_condition(
            text=period.native_text, code=period.native_code, is_night=is_night
        )
        if mapped is not None:
            return mapped
    cond = period.condition
    if is_night and cond == "sunny":
        return "clear-night"
    if not is_night and cond == "clear-night":
        return "sunny"
    return cond


def _kmh_to_knots(speed_kmh: float) -> float:
    """Convert km/h to knots using Home Assistant's unit converter."""
    return round(
        SpeedConverter.convert(
            speed_kmh, UnitOfSpeed.KILOMETERS_PER_HOUR, UnitOfSpeed.KNOTS
        ),
        1,
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SgWeatherAqConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Singapore weather entity."""
    coordinator = entry.runtime_data
    async_add_entities([SgWeatherEntity(coordinator, entry)])


class SgWeatherEntity(SingleCoordinatorWeatherEntity[SgWeatherAqCoordinator]):
    """Home Assistant weather entity backed by data.gov.sg NEA APIs."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_attribution = ATTRIBUTION
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_wind_speed_unit = UnitOfSpeed.KNOTS
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_DAILY | WeatherEntityFeature.FORECAST_HOURLY
    )

    def __init__(
        self,
        coordinator: SgWeatherAqCoordinator,
        entry: SgWeatherAqConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_weather"
        self._attr_device_info = build_device_info(
            entry.entry_id, coordinator.location_name
        )

    @property
    def condition(self) -> str | None:
        """Return the current weather condition."""
        return self.coordinator.data.condition

    @property
    def native_temperature(self) -> float | None:
        """Return the nearest-station temperature in Celsius."""
        return self.coordinator.data.temperature.value

    @property
    def native_apparent_temperature(self) -> float | None:
        """Return computed Steadman apparent temperature ('feels like') in Celsius."""
        return self.coordinator.data.apparent_temperature

    @property
    def native_dew_point(self) -> float | None:
        """Return computed Magnus-Tetens dew point in Celsius."""
        return self.coordinator.data.dew_point

    @property
    def humidity(self) -> float | None:
        """Return the nearest-station relative humidity (%)."""
        return self.coordinator.data.humidity.value

    @property
    def native_wind_speed(self) -> float | None:
        """Return the nearest-station wind speed in knots."""
        return self.coordinator.data.wind_speed.value

    @property
    def wind_bearing(self) -> float | None:
        """Return the nearest-station wind direction in degrees."""
        return self.coordinator.data.wind_direction.value

    @property
    def uv_index(self) -> float | None:
        """Return the latest hourly UV index."""
        return self.coordinator.data.uv_index

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return NEA area, region, and station metadata."""
        data = self.coordinator.data
        return {
            "area": data.area,
            "region": data.region,
            "two_hour_forecast": data.two_hour_forecast,
            "two_hour_valid_period": data.two_hour_valid_period,
            "twenty_four_hour_forecast": data.twenty_four_hour_forecast,
            "twenty_four_hour_valid_period": data.twenty_four_hour_valid_period,
            "temperature_station": data.temperature.station_name,
            "humidity_station": data.humidity.station_name,
            "rainfall_station": data.rainfall.station_name,
            "wind_station": data.wind_speed.station_name,
        }

    @callback
    def _async_forecast_daily(self) -> list[Forecast] | None:
        """Return the 4-day daily weather outlook."""
        forecasts: list[Forecast] = []
        for item in self.coordinator.data.daily_forecast:
            entry: Forecast = {
                "datetime": item.datetime,
                "condition": item.condition,
                "native_temperature": item.temp_high,
                "native_templow": item.temp_low,
            }
            if item.humidity_high is not None:
                entry["humidity"] = item.humidity_high
            if item.wind_speed_kmh is not None:
                entry["native_wind_speed"] = _kmh_to_knots(item.wind_speed_kmh)
            if item.wind_bearing is not None:
                entry["wind_bearing"] = item.wind_bearing
            forecasts.append(entry)
        return forecasts

    @callback
    def _async_forecast_hourly(self) -> list[Forecast] | None:
        """Return densified 1-hour forecast steps anchored with the 2-hour local forecast."""
        data = self.coordinator.data
        ref_now = data.reference_time or dt_util.utcnow()
        current_hour = ref_now.astimezone(SGT_TZ).replace(
            minute=0, second=0, microsecond=0
        )

        forecasts: list[Forecast] = []
        seen_slots: set[datetime] = set()

        for item in data.hourly_forecast:
            if len(forecasts) >= MAX_HOURLY_FORECAST_STEPS:
                break

            start_dt = parse_iso_datetime(item.datetime)
            end_dt = parse_iso_datetime(item.end_datetime)

            # Backward-compatible path when ForecastPeriod has no end_datetime
            if start_dt is None or end_dt is None or end_dt <= start_dt:
                entry: Forecast = {
                    "datetime": item.datetime,
                    "condition": item.condition,
                    "native_temperature": _estimate_period_temperature(item),
                }
                if item.humidity_high is not None:
                    entry["humidity"] = item.humidity_high
                if item.wind_speed_kmh is not None:
                    entry["native_wind_speed"] = _kmh_to_knots(item.wind_speed_kmh)
                if item.wind_bearing is not None:
                    entry["wind_bearing"] = item.wind_bearing
                forecasts.append(entry)
                continue

            start_sgt = start_dt.astimezone(SGT_TZ).replace(
                minute=0, second=0, microsecond=0
            )
            end_sgt = end_dt.astimezone(SGT_TZ)
            slot_dt = max(start_sgt, current_hour)

            while slot_dt < end_sgt and len(forecasts) < MAX_HOURLY_FORECAST_STEPS:
                if slot_dt not in seen_slots:
                    seen_slots.add(slot_dt)
                    slot_is_night = slot_dt.hour < 7 or slot_dt.hour >= 19
                    delta = slot_dt - current_hour

                    if (
                        timedelta(0) <= delta < timedelta(hours=2)
                        and data.two_hour_forecast
                    ):
                        condition = map_nea_condition(
                            text=data.two_hour_forecast, is_night=slot_is_night
                        )
                    else:
                        condition = _resolve_slot_condition(
                            item, is_night=slot_is_night
                        )

                    entry = {
                        "datetime": slot_dt.isoformat(),
                        "condition": condition,
                        "native_temperature": _interpolate_diurnal_temperature(
                            slot_dt.hour, item.temp_low, item.temp_high
                        ),
                    }
                    if item.humidity_high is not None:
                        entry["humidity"] = item.humidity_high
                    if item.wind_speed_kmh is not None:
                        entry["native_wind_speed"] = _kmh_to_knots(item.wind_speed_kmh)
                    if item.wind_bearing is not None:
                        entry["wind_bearing"] = item.wind_bearing
                    forecasts.append(entry)
                slot_dt += timedelta(hours=1)

        return forecasts
