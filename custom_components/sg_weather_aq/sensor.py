"""Sensor platform for Singapore Weather & Air Quality (data.gov.sg)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
    CONCENTRATION_MILLIGRAMS_PER_CUBIC_METER,
    DEGREE,
    PERCENTAGE,
    UV_INDEX,
    UnitOfPrecipitationDepth,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import SgWeatherAqConfigEntry
from .api import (
    SgWeatherAqData,
    classify_pm25_band,
    classify_psi_band,
    classify_uv_band,
)
from .const import ATTRIBUTION, DOMAIN, MANUFACTURER
from .coordinator import SgWeatherAqCoordinator


@dataclass(frozen=True, kw_only=True)
class SgSensorEntityDescription(SensorEntityDescription):
    """Describes a Singapore Weather & Air Quality sensor."""

    value_fn: Callable[[SgWeatherAqData], float | str | None]
    attrs_fn: Callable[[SgWeatherAqData], dict[str, Any]] | None = None


SENSORS: tuple[SgSensorEntityDescription, ...] = (
    # --- Air Quality (Regional) ---
    SgSensorEntityDescription(
        key="pm25_1h",
        name="PM2.5 (1-Hour)",
        device_class=SensorDeviceClass.PM25,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
        value_fn=lambda d: d.air_quality.pm25_1h,
        attrs_fn=lambda d: {
            "region": d.air_quality.region,
            "band": classify_pm25_band(d.air_quality.pm25_1h),
            "timestamp": d.air_quality.pm25_timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="pm25_24h",
        name="PM2.5 (24-Hour)",
        device_class=SensorDeviceClass.PM25,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
        value_fn=lambda d: d.air_quality.pm25_24h,
        attrs_fn=lambda d: {
            "region": d.air_quality.region,
            "timestamp": d.air_quality.psi_timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="pm10_24h",
        name="PM10 (24-Hour)",
        device_class=SensorDeviceClass.PM10,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
        value_fn=lambda d: d.air_quality.pm10_24h,
        attrs_fn=lambda d: {
            "region": d.air_quality.region,
            "timestamp": d.air_quality.psi_timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="psi_24h",
        name="PSI (24-Hour)",
        device_class=SensorDeviceClass.AQI,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.air_quality.psi_24h,
        attrs_fn=lambda d: {
            "region": d.air_quality.region,
            "band": classify_psi_band(d.air_quality.psi_24h),
            "timestamp": d.air_quality.psi_timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="psi_band",
        name="Air Quality Band",
        icon="mdi:air-filter",
        value_fn=lambda d: classify_psi_band(d.air_quality.psi_24h),
        attrs_fn=lambda d: {
            "region": d.air_quality.region,
            "psi_24h": d.air_quality.psi_24h,
        },
    ),
    SgSensorEntityDescription(
        key="o3_8h_max",
        name="Ozone (8-Hour Max)",
        device_class=SensorDeviceClass.OZONE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
        value_fn=lambda d: d.air_quality.o3_8h_max,
        attrs_fn=lambda d: {"region": d.air_quality.region},
    ),
    SgSensorEntityDescription(
        key="no2_1h_max",
        name="NO₂ (1-Hour Max)",
        device_class=SensorDeviceClass.NITROGEN_DIOXIDE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
        value_fn=lambda d: d.air_quality.no2_1h_max,
        attrs_fn=lambda d: {"region": d.air_quality.region},
    ),
    SgSensorEntityDescription(
        key="so2_24h",
        name="SO₂ (24-Hour)",
        device_class=SensorDeviceClass.SULPHUR_DIOXIDE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
        value_fn=lambda d: d.air_quality.so2_24h,
        attrs_fn=lambda d: {"region": d.air_quality.region},
    ),
    SgSensorEntityDescription(
        key="co_8h_max",
        name="CO (8-Hour Max)",
        device_class=SensorDeviceClass.CO,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=CONCENTRATION_MILLIGRAMS_PER_CUBIC_METER,
        value_fn=lambda d: d.air_quality.co_8h_max,
        attrs_fn=lambda d: {"region": d.air_quality.region},
    ),
    # --- Weather Observations (Nearest Station / Island-Wide) ---
    SgSensorEntityDescription(
        key="temperature",
        name="Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda d: d.temperature.value,
        attrs_fn=lambda d: {
            "station_id": d.temperature.station_id,
            "station_name": d.temperature.station_name,
            "distance_km": d.temperature.distance_km,
            "timestamp": d.temperature.timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="humidity",
        name="Humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda d: d.humidity.value,
        attrs_fn=lambda d: {
            "station_id": d.humidity.station_id,
            "station_name": d.humidity.station_name,
            "distance_km": d.humidity.distance_km,
            "timestamp": d.humidity.timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="rainfall",
        name="Rainfall (5-Min)",
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        value_fn=lambda d: d.rainfall.value,
        attrs_fn=lambda d: {
            "station_id": d.rainfall.station_id,
            "station_name": d.rainfall.station_name,
            "distance_km": d.rainfall.distance_km,
            "timestamp": d.rainfall.timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="wind_speed",
        name="Wind Speed",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.KNOTS,
        value_fn=lambda d: d.wind_speed.value,
        attrs_fn=lambda d: {
            "station_id": d.wind_speed.station_id,
            "station_name": d.wind_speed.station_name,
            "distance_km": d.wind_speed.distance_km,
            "timestamp": d.wind_speed.timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="wind_direction",
        name="Wind Direction",
        device_class=SensorDeviceClass.WIND_DIRECTION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=DEGREE,
        value_fn=lambda d: d.wind_direction.value,
        attrs_fn=lambda d: {
            "station_id": d.wind_direction.station_id,
            "station_name": d.wind_direction.station_name,
            "distance_km": d.wind_direction.distance_km,
            "timestamp": d.wind_direction.timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="uv_index",
        name="UV Index",
        icon="mdi:weather-sunny-alert",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UV_INDEX,
        value_fn=lambda d: d.uv_index,
        attrs_fn=lambda d: {
            "band": classify_uv_band(d.uv_index),
            "timestamp": d.uv_timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="two_hour_forecast",
        name="2-Hour Forecast",
        icon="mdi:weather-partly-cloudy",
        value_fn=lambda d: d.two_hour_forecast,
        attrs_fn=lambda d: {
            "area": d.area,
            "valid_period": d.two_hour_valid_period,
            "twenty_four_hour_forecast": d.twenty_four_hour_forecast,
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SgWeatherAqConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Singapore Weather & Air Quality sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        SgWeatherAqSensor(coordinator, entry, description) for description in SENSORS
    )


class SgWeatherAqSensor(CoordinatorEntity[SgWeatherAqCoordinator], SensorEntity):
    """Representation of a Singapore Weather & Air Quality sensor."""

    entity_description: SgSensorEntityDescription
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(
        self,
        coordinator: SgWeatherAqCoordinator,
        entry: SgWeatherAqConfigEntry,
        description: SgSensorEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"Singapore Weather ({coordinator.location_name})",
            manufacturer=MANUFACTURER,
            model="NEA Real-Time Weather & Air Quality",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://data.gov.sg",
        )

    @property
    def native_value(self) -> float | str | None:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return station, region, or band metadata."""
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)
