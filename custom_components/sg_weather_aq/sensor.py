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
    DEGREE,
    PERCENTAGE,
    UV_INDEX,
    UnitOfPrecipitationDepth,
    UnitOfSpeed,
    UnitOfTemperature,
)

try:
    from homeassistant.const import UnitOfDensity

    UNIT_UG_M3 = UnitOfDensity.MICROGRAMS_PER_CUBIC_METER
    UNIT_MG_M3 = UnitOfDensity.MILLIGRAMS_PER_CUBIC_METER
except ImportError:  # Home Assistant < 2026.8
    from homeassistant.const import (
        CONCENTRATION_MICROGRAMS_PER_CUBIC_METER as UNIT_UG_M3,
        CONCENTRATION_MILLIGRAMS_PER_CUBIC_METER as UNIT_MG_M3,
    )
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import SgWeatherAqConfigEntry
from .api import (
    SgWeatherAqData,
    classify_pm25_band,
    classify_psi_band,
    classify_uv_band,
)
from .const import ATTRIBUTION, PM25_BAND_OPTIONS, PSI_BAND_OPTIONS
from .coordinator import SgWeatherAqCoordinator
from .entity import build_device_info


@dataclass(frozen=True, kw_only=True)
class SgSensorEntityDescription(SensorEntityDescription):
    """Describes a Singapore Weather & Air Quality sensor."""

    value_fn: Callable[[SgWeatherAqData], float | str | None]
    attrs_fn: Callable[[SgWeatherAqData], dict[str, Any]] | None = None


SENSORS: tuple[SgSensorEntityDescription, ...] = (
    # --- Air Quality (Regional) ---
    SgSensorEntityDescription(
        key="pm25_1h",
        translation_key="pm25_1h",
        device_class=SensorDeviceClass.PM25,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UNIT_UG_M3,
        suggested_display_precision=0,
        value_fn=lambda d: d.air_quality.pm25_1h,
        attrs_fn=lambda d: {
            "region": d.air_quality.region,
            "band": classify_pm25_band(d.air_quality.pm25_1h),
            "timestamp": d.air_quality.pm25_timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="pm25_band",
        translation_key="pm25_band",
        device_class=SensorDeviceClass.ENUM,
        options=PM25_BAND_OPTIONS,
        icon="mdi:blur",
        value_fn=lambda d: classify_pm25_band(d.air_quality.pm25_1h),
        attrs_fn=lambda d: {
            "region": d.air_quality.region,
            "pm25_1h": d.air_quality.pm25_1h,
        },
    ),
    SgSensorEntityDescription(
        key="pm25_24h",
        translation_key="pm25_24h",
        device_class=SensorDeviceClass.PM25,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UNIT_UG_M3,
        suggested_display_precision=0,
        value_fn=lambda d: d.air_quality.pm25_24h,
        attrs_fn=lambda d: {
            "region": d.air_quality.region,
            "timestamp": d.air_quality.psi_timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="pm10_24h",
        translation_key="pm10_24h",
        device_class=SensorDeviceClass.PM10,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UNIT_UG_M3,
        suggested_display_precision=0,
        value_fn=lambda d: d.air_quality.pm10_24h,
        attrs_fn=lambda d: {
            "region": d.air_quality.region,
            "timestamp": d.air_quality.psi_timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="psi_24h",
        translation_key="psi_24h",
        device_class=SensorDeviceClass.AQI,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda d: d.air_quality.psi_24h,
        attrs_fn=lambda d: {
            "region": d.air_quality.region,
            "band": classify_psi_band(d.air_quality.psi_24h),
            "timestamp": d.air_quality.psi_timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="psi_band",
        translation_key="psi_band",
        device_class=SensorDeviceClass.ENUM,
        options=PSI_BAND_OPTIONS,
        icon="mdi:air-filter",
        value_fn=lambda d: classify_psi_band(d.air_quality.psi_24h),
        attrs_fn=lambda d: {
            "region": d.air_quality.region,
            "psi_24h": d.air_quality.psi_24h,
        },
    ),
    SgSensorEntityDescription(
        key="o3_8h_max",
        translation_key="o3_8h_max",
        device_class=SensorDeviceClass.OZONE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UNIT_UG_M3,
        suggested_display_precision=0,
        value_fn=lambda d: d.air_quality.o3_8h_max,
        attrs_fn=lambda d: {"region": d.air_quality.region},
    ),
    SgSensorEntityDescription(
        key="no2_1h_max",
        translation_key="no2_1h_max",
        device_class=SensorDeviceClass.NITROGEN_DIOXIDE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UNIT_UG_M3,
        suggested_display_precision=0,
        value_fn=lambda d: d.air_quality.no2_1h_max,
        attrs_fn=lambda d: {"region": d.air_quality.region},
    ),
    SgSensorEntityDescription(
        key="so2_24h",
        translation_key="so2_24h",
        device_class=SensorDeviceClass.SULPHUR_DIOXIDE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UNIT_UG_M3,
        suggested_display_precision=0,
        value_fn=lambda d: d.air_quality.so2_24h,
        attrs_fn=lambda d: {"region": d.air_quality.region},
    ),
    SgSensorEntityDescription(
        key="co_8h_max",
        translation_key="co_8h_max",
        device_class=SensorDeviceClass.CO,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UNIT_MG_M3,
        suggested_display_precision=2,
        value_fn=lambda d: d.air_quality.co_8h_max,
        attrs_fn=lambda d: {"region": d.air_quality.region},
    ),
    # --- Weather Observations (Nearest Station / Island-Wide) ---
    SgSensorEntityDescription(
        key="temperature",
        translation_key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda d: d.temperature.value,
        attrs_fn=lambda d: {
            "station_id": d.temperature.station_id,
            "station_name": d.temperature.station_name,
            "distance_km": d.temperature.distance_km,
            "timestamp": d.temperature.timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="apparent_temperature",
        translation_key="apparent_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda d: d.apparent_temperature,
        attrs_fn=lambda d: {
            "temperature_station": d.temperature.station_name,
            "humidity_station": d.humidity.station_name,
            "wind_station": d.wind_speed.station_name,
        },
    ),
    SgSensorEntityDescription(
        key="dew_point",
        translation_key="dew_point",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda d: d.dew_point,
        attrs_fn=lambda d: {
            "temperature_station": d.temperature.station_name,
            "humidity_station": d.humidity.station_name,
        },
    ),
    SgSensorEntityDescription(
        key="humidity",
        translation_key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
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
        translation_key="rainfall",
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        suggested_display_precision=1,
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
        translation_key="wind_speed",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.KNOTS,
        suggested_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        suggested_display_precision=1,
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
        translation_key="wind_direction",
        device_class=SensorDeviceClass.WIND_DIRECTION,
        state_class=SensorStateClass.MEASUREMENT_ANGLE,
        native_unit_of_measurement=DEGREE,
        suggested_display_precision=0,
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
        translation_key="uv_index",
        icon="mdi:weather-sunny-alert",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UV_INDEX,
        suggested_display_precision=0,
        value_fn=lambda d: d.uv_index,
        attrs_fn=lambda d: {
            "band": classify_uv_band(d.uv_index),
            "timestamp": d.uv_timestamp,
        },
    ),
    SgSensorEntityDescription(
        key="two_hour_forecast",
        translation_key="two_hour_forecast",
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
        self._attr_device_info = build_device_info(
            entry.entry_id, coordinator.location_name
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
