"""Lightweight Home Assistant & aiohttp stubs for running unit tests without HA installed."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import StrEnum
from pathlib import Path
import sys
import types
from typing import Any, Generic, TypeVar

ROOT = Path(__file__).resolve().parents[1]
CUSTOM_COMPONENTS_DIR = ROOT / "custom_components"

_T = TypeVar("_T")


def install_stubs() -> None:
    """Install minimal aiohttp and homeassistant stubs into sys.modules if absent."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    if "aiohttp" not in sys.modules:
        aiohttp_mod = types.ModuleType("aiohttp")

        class ClientError(Exception):
            pass

        class ContentTypeError(ClientError):
            pass

        aiohttp_mod.ClientSession = object
        aiohttp_mod.ClientError = ClientError
        aiohttp_mod.ContentTypeError = ContentTypeError
        aiohttp_mod.ClientTimeout = lambda total=15: total
        sys.modules["aiohttp"] = aiohttp_mod

    if "homeassistant" in sys.modules:
        return

    def _pkg(name: str) -> types.ModuleType:
        mod = types.ModuleType(name)
        mod.__path__ = []
        sys.modules[name] = mod
        return mod

    _pkg("homeassistant")
    _pkg("homeassistant.components")
    _pkg("homeassistant.helpers")
    _pkg("homeassistant.util")

    # homeassistant.const
    const = types.ModuleType("homeassistant.const")
    const.CONF_LATITUDE = "latitude"
    const.CONF_LONGITUDE = "longitude"
    const.CONF_NAME = "name"
    const.CONCENTRATION_MICROGRAMS_PER_CUBIC_METER = "µg/m³"
    const.CONCENTRATION_MILLIGRAMS_PER_CUBIC_METER = "mg/m³"
    const.DEGREE = "°"
    const.PERCENTAGE = "%"
    const.UV_INDEX = "UV index"

    class Platform(StrEnum):
        WEATHER = "weather"
        SENSOR = "sensor"

    class UnitOfTemperature(StrEnum):
        CELSIUS = "°C"

    class UnitOfSpeed(StrEnum):
        KNOTS = "kn"
        KILOMETERS_PER_HOUR = "km/h"

    class UnitOfPrecipitationDepth(StrEnum):
        MILLIMETERS = "mm"

    const.Platform = Platform
    const.UnitOfTemperature = UnitOfTemperature
    const.UnitOfSpeed = UnitOfSpeed
    const.UnitOfPrecipitationDepth = UnitOfPrecipitationDepth
    sys.modules["homeassistant.const"] = const

    # homeassistant.core
    core = types.ModuleType("homeassistant.core")

    class HomeAssistant:
        def __init__(self) -> None:
            self.data: dict[str, Any] = {}
            self.states = types.SimpleNamespace(get=lambda _eid: None)

    core.HomeAssistant = HomeAssistant
    core.callback = lambda fn: fn
    sys.modules["homeassistant.core"] = core

    # homeassistant.exceptions
    exc = types.ModuleType("homeassistant.exceptions")

    class ConfigEntryAuthFailed(Exception):
        pass

    exc.ConfigEntryAuthFailed = ConfigEntryAuthFailed
    sys.modules["homeassistant.exceptions"] = exc

    # homeassistant.config_entries
    ce = types.ModuleType("homeassistant.config_entries")

    class ConfigEntry(Generic[_T]):
        def __init__(
            self,
            entry_id: str = "entry_1",
            title: str = "Singapore",
            data: dict[str, Any] | None = None,
            options: dict[str, Any] | None = None,
            version: int = 1,
        ) -> None:
            self.entry_id = entry_id
            self.title = title
            self.data = data or {}
            self.options = options or {}
            self.version = version
            self.runtime_data: Any = None

    ce.ConfigEntry = ConfigEntry
    ce.ConfigFlow = object
    ce.ConfigFlowResult = dict
    ce.OptionsFlow = object
    sys.modules["homeassistant.config_entries"] = ce

    # homeassistant.util.dt
    dt_mod = types.ModuleType("homeassistant.util.dt")
    dt_mod.utcnow = lambda: datetime.now(timezone.utc)
    dt_mod.now = lambda: datetime.now(timezone(timedelta(hours=8)))
    sys.modules["homeassistant.util.dt"] = dt_mod
    sys.modules["homeassistant.util"].dt = dt_mod

    # homeassistant.util.unit_conversion
    uc = types.ModuleType("homeassistant.util.unit_conversion")

    class SpeedConverter:
        @staticmethod
        def convert(value: float, from_unit: str, to_unit: str) -> float:
            if from_unit == "km/h" and to_unit == "kn":
                return value / 1.852
            return value

    uc.SpeedConverter = SpeedConverter
    sys.modules["homeassistant.util.unit_conversion"] = uc

    # homeassistant.helpers.aiohttp_client
    ahc = types.ModuleType("homeassistant.helpers.aiohttp_client")
    ahc.async_get_clientsession = lambda _hass: object()
    sys.modules["homeassistant.helpers.aiohttp_client"] = ahc

    # homeassistant.helpers.device_registry
    dr = types.ModuleType("homeassistant.helpers.device_registry")

    class DeviceEntryType(StrEnum):
        SERVICE = "service"

    class DeviceInfo(dict):
        def __init__(self, **kwargs: Any) -> None:
            super().__init__(**kwargs)

    dr.DeviceEntryType = DeviceEntryType
    dr.DeviceInfo = DeviceInfo
    sys.modules["homeassistant.helpers.device_registry"] = dr

    # homeassistant.helpers.entity_platform
    ep = types.ModuleType("homeassistant.helpers.entity_platform")
    ep.AddEntitiesCallback = Any
    sys.modules["homeassistant.helpers.entity_platform"] = ep

    # homeassistant.helpers.update_coordinator
    uc_mod = types.ModuleType("homeassistant.helpers.update_coordinator")

    class UpdateFailed(Exception):
        pass

    class DataUpdateCoordinator(Generic[_T]):
        def __init__(
            self,
            hass: Any,
            logger: Any,
            *,
            name: str,
            update_interval: timedelta | None = None,
        ) -> None:
            self.hass = hass
            self.logger = logger
            self.name = name
            self.update_interval = update_interval
            self.data: Any = None
            self.last_update_success = True

    class CoordinatorEntity(Generic[_T]):
        def __init__(self, coordinator: _T, context: Any = None) -> None:
            self.coordinator = coordinator

    uc_mod.UpdateFailed = UpdateFailed
    uc_mod.DataUpdateCoordinator = DataUpdateCoordinator
    uc_mod.CoordinatorEntity = CoordinatorEntity
    sys.modules["homeassistant.helpers.update_coordinator"] = uc_mod

    # homeassistant.components.weather
    w_mod = types.ModuleType("homeassistant.components.weather")

    class WeatherEntityFeature:
        FORECAST_DAILY = 1
        FORECAST_HOURLY = 2

    class WeatherEntity:
        pass

    class SingleCoordinatorWeatherEntity(CoordinatorEntity[_T], WeatherEntity):
        pass

    w_mod.Forecast = dict
    w_mod.WeatherEntity = WeatherEntity
    w_mod.SingleCoordinatorWeatherEntity = SingleCoordinatorWeatherEntity
    w_mod.WeatherEntityFeature = WeatherEntityFeature
    sys.modules["homeassistant.components.weather"] = w_mod

    # homeassistant.components.sensor
    s_mod = types.ModuleType("homeassistant.components.sensor")

    class SensorDeviceClass(StrEnum):
        AQI = "aqi"
        CO = "carbon_monoxide"
        ENUM = "enum"
        HUMIDITY = "humidity"
        NITROGEN_DIOXIDE = "nitrogen_dioxide"
        OZONE = "ozone"
        PM10 = "pm10"
        PM25 = "pm25"
        PRECIPITATION = "precipitation"
        SULPHUR_DIOXIDE = "sulphur_dioxide"
        TEMPERATURE = "temperature"
        WIND_DIRECTION = "wind_direction"
        WIND_SPEED = "wind_speed"

    class SensorStateClass(StrEnum):
        MEASUREMENT = "measurement"
        MEASUREMENT_ANGLE = "measurement_angle"

    @dataclass(frozen=True, kw_only=True)
    class SensorEntityDescription:
        key: str
        name: str | None = None
        translation_key: str | None = None
        device_class: Any = None
        state_class: Any = None
        native_unit_of_measurement: str | None = None
        suggested_unit_of_measurement: str | None = None
        suggested_display_precision: int | None = None
        options: list[str] | None = None
        icon: str | None = None

    class SensorEntity:
        pass

    s_mod.SensorDeviceClass = SensorDeviceClass
    s_mod.SensorStateClass = SensorStateClass
    s_mod.SensorEntityDescription = SensorEntityDescription
    s_mod.SensorEntity = SensorEntity
    sys.modules["homeassistant.components.sensor"] = s_mod

    # homeassistant.components.diagnostics
    diag_mod = types.ModuleType("homeassistant.components.diagnostics")

    def async_redact_data(data: dict[str, Any], to_redact: set[str]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for k, v in data.items():
            if k in to_redact:
                result[k] = "**REDACTED**"
            elif isinstance(v, dict):
                result[k] = async_redact_data(v, to_redact)
            else:
                result[k] = v
        return result

    diag_mod.async_redact_data = async_redact_data
    sys.modules["homeassistant.components.diagnostics"] = diag_mod
