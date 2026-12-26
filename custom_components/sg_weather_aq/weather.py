"""Weather platform for Singapore Weather & Air Quality (data.gov.sg)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.weather import (
    Forecast,
    WeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.const import UnitOfSpeed, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import SgWeatherAqConfigEntry
from .const import ATTRIBUTION, DOMAIN, MANUFACTURER
from .coordinator import SgWeatherAqCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SgWeatherAqConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Singapore weather entity."""
    coordinator = entry.runtime_data
    async_add_entities([SgWeatherEntity(coordinator, entry)])


class SgWeatherEntity(CoordinatorEntity[SgWeatherAqCoordinator], WeatherEntity):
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
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"Singapore Weather ({coordinator.location_name})",
            manufacturer=MANUFACTURER,
            model="NEA Real-Time Weather & Air Quality",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://data.gov.sg",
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

    async def async_forecast_daily(self) -> list[Forecast] | None:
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
                # Convert km/h to knots to match native_wind_speed_unit
                entry["native_wind_speed"] = round(item.wind_speed_kmh / 1.852, 1)
            if item.wind_bearing is not None:
                entry["wind_bearing"] = item.wind_bearing
            forecasts.append(entry)
        return forecasts

    async def async_forecast_hourly(self) -> list[Forecast] | None:
        """Return the 24-hour regional period forecasts."""
        forecasts: list[Forecast] = []
        for item in self.coordinator.data.hourly_forecast:
            entry: Forecast = {
                "datetime": item.datetime,
                "condition": item.condition,
                "native_temperature": item.temp_high,
                "native_templow": item.temp_low,
            }
            if item.humidity_high is not None:
                entry["humidity"] = item.humidity_high
            if item.wind_speed_kmh is not None:
                entry["native_wind_speed"] = round(item.wind_speed_kmh / 1.852, 1)
            if item.wind_bearing is not None:
                entry["wind_bearing"] = item.wind_bearing
            forecasts.append(entry)
        return forecasts
