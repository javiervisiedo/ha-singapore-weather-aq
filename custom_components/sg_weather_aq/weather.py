"""Weather platform for Singapore Weather & Air Quality (data.gov.sg)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.weather import (
    Forecast,
    SingleCoordinatorWeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.const import UnitOfSpeed, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util.unit_conversion import SpeedConverter

from . import SgWeatherAqConfigEntry
from .api import SGT_TZ, ForecastPeriod, parse_iso_datetime
from .const import ATTRIBUTION
from .coordinator import SgWeatherAqCoordinator
from .entity import build_device_info


def _estimate_period_temperature(item: ForecastPeriod) -> float | None:
    """Estimate a sensible temperature for a multi-hour period from the 24h range."""
    if item.temp_low is None and item.temp_high is None:
        return None
    if item.temp_low is None:
        return item.temp_high
    if item.temp_high is None:
        return item.temp_low

    start_dt = parse_iso_datetime(item.datetime)
    if start_dt is not None:
        sgt_hour = start_dt.astimezone(SGT_TZ).hour
        if sgt_hour < 7 or sgt_hour >= 22:
            return item.temp_low
        if 11 <= sgt_hour < 17:
            return item.temp_high
    return round((item.temp_low + item.temp_high) / 2, 1)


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
        """Return the 24-hour regional period forecasts."""
        forecasts: list[Forecast] = []
        for item in self.coordinator.data.hourly_forecast:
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
        return forecasts
