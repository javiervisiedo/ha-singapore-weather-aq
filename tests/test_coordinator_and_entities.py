"""Unit tests for coordinator, entities, weather forecasts, and diagnostics."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import types
import unittest

from tests._ha_stubs import install_stubs

install_stubs()

from homeassistant.components.sensor import (  # noqa: E402
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.components.weather import SingleCoordinatorWeatherEntity  # noqa: E402
from homeassistant.config_entries import ConfigEntry  # noqa: E402
from homeassistant.const import UnitOfSpeed  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.exceptions import ConfigEntryAuthFailed  # noqa: E402
from homeassistant.helpers.update_coordinator import UpdateFailed  # noqa: E402
from homeassistant.util import dt as dt_util  # noqa: E402

from custom_components.sg_weather_aq import (  # noqa: E402
    api,
    const,
    coordinator as coord_mod,
    diagnostics,
    entity as entity_mod,
    sensor as sensor_mod,
    weather as weather_mod,
)

ROOT = Path(__file__).resolve().parents[1]
COMP_DIR = ROOT / "custom_components" / "sg_weather_aq"


class _StubClient:
    """Controllable stub for SgDataGovClient."""

    def __init__(self, handler) -> None:
        self._handler = handler
        self.called_endpoints: list[str] = []

    async def fetch_endpoint(self, endpoint: str):
        self.called_endpoints.append(endpoint)
        return self._handler(endpoint)


class TestCoordinatorAndEntities(unittest.IsolatedAsyncioTestCase):
    """Test coordinator resilience, entity metadata, weather, and diagnostics."""

    def test_device_info_naming(self) -> None:
        default_info = entity_mod.build_device_info("e1", "Singapore")
        self.assertEqual(default_info["name"], "Singapore")
        custom_info = entity_mod.build_device_info("e2", "East Coast")
        self.assertEqual(custom_info["name"], "East Coast")
        blank_info = entity_mod.build_device_info("e3", "   ")
        self.assertEqual(blank_info["name"], "Singapore")

    def test_sensor_descriptions_and_translations(self) -> None:
        self.assertEqual(len(sensor_mod.SENSORS), 19)
        by_key = {d.key: d for d in sensor_mod.SENSORS}

        # Wind direction requires MEASUREMENT_ANGLE in HA 2025.4+
        wd = by_key["wind_direction"]
        self.assertEqual(wd.device_class, SensorDeviceClass.WIND_DIRECTION)
        self.assertEqual(wd.state_class, SensorStateClass.MEASUREMENT_ANGLE)
        self.assertEqual(wd.suggested_display_precision, 0)

        # Wind speed native knots + suggested km/h
        ws = by_key["wind_speed"]
        self.assertEqual(ws.native_unit_of_measurement, UnitOfSpeed.KNOTS)
        self.assertEqual(
            ws.suggested_unit_of_measurement, UnitOfSpeed.KILOMETERS_PER_HOUR
        )

        # PSI band & PM2.5 band must be ENUM with exact options
        pb = by_key["psi_band"]
        self.assertEqual(pb.device_class, SensorDeviceClass.ENUM)
        self.assertEqual(pb.options, const.PSI_BAND_OPTIONS)

        pm_b = by_key["pm25_band"]
        self.assertEqual(pm_b.device_class, SensorDeviceClass.ENUM)
        self.assertEqual(pm_b.options, const.PM25_BAND_OPTIONS)

        # Computed apparent temperature & dew point sensors
        for key in ("apparent_temperature", "dew_point"):
            desc = by_key[key]
            self.assertEqual(desc.device_class, SensorDeviceClass.TEMPERATURE)
            self.assertEqual(desc.state_class, SensorStateClass.MEASUREMENT)
            self.assertEqual(desc.suggested_display_precision, 1)

        # Display precisions
        expected_precision = {
            "psi_24h": 0,
            "pm25_1h": 0,
            "pm25_24h": 0,
            "pm10_24h": 0,
            "o3_8h_max": 0,
            "no2_1h_max": 0,
            "so2_24h": 0,
            "humidity": 0,
            "wind_direction": 0,
            "uv_index": 0,
            "temperature": 1,
            "apparent_temperature": 1,
            "dew_point": 1,
            "rainfall": 1,
            "wind_speed": 1,
            "co_8h_max": 2,
        }
        for key, prec in expected_precision.items():
            self.assertEqual(
                by_key[key].suggested_display_precision, prec, f"precision for {key}"
            )

        # Translation keys match byte-identical strings.json & translations/en.json
        strings_raw = (COMP_DIR / "strings.json").read_text(encoding="utf-8")
        en_raw = (COMP_DIR / "translations" / "en.json").read_text(encoding="utf-8")
        self.assertEqual(strings_raw, en_raw)
        strings = json.loads(strings_raw)
        for desc in sensor_mod.SENSORS:
            self.assertEqual(desc.translation_key, desc.key)
            self.assertIn(desc.key, strings["entity"]["sensor"])

    def test_weather_entity_properties_and_legacy_hourly(self) -> None:
        self.assertTrue(
            issubclass(weather_mod.SgWeatherEntity, SingleCoordinatorWeatherEntity)
        )
        hass = HomeAssistant()
        entry = ConfigEntry(entry_id="abc123", title="Singapore")
        coord = coord_mod.SgWeatherAqCoordinator(
            hass,
            _StubClient(lambda _ep: {}),
            name="Singapore",
            latitude=1.35,
            longitude=103.82,
        )
        coord.data = api.SgWeatherAqData(
            temperature=api.StationReading(30.0),
            humidity=api.StationReading(80.0),
            wind_speed=api.StationReading(0.0),
            daily_forecast=[
                api.ForecastPeriod(
                    datetime="2026-12-27T00:00:00+08:00",
                    condition="rainy",
                    temp_high=32.0,
                    temp_low=24.0,
                    wind_speed_kmh=18.52,
                    wind_bearing=45.0,
                )
            ],
            hourly_forecast=[
                api.ForecastPeriod(
                    datetime="2026-12-26T05:00:00+08:00",
                    condition="clear-night",
                    temp_high=32.0,
                    temp_low=24.0,
                    wind_speed_kmh=18.52,
                ),
                api.ForecastPeriod(
                    datetime="2026-12-26T14:00:00+08:00",
                    condition="sunny",
                    temp_high=32.0,
                    temp_low=24.0,
                ),
            ],
        )
        ent = weather_mod.SgWeatherEntity(coord, entry)
        self.assertEqual(ent._attr_unique_id, "abc123_weather")
        self.assertEqual(ent.native_dew_point, 26.2)
        self.assertEqual(ent.native_apparent_temperature, 37.2)

        daily = ent._async_forecast_daily()
        self.assertEqual(len(daily), 1)
        self.assertEqual(daily[0]["native_wind_speed"], 10.0)
        self.assertEqual(daily[0]["native_temperature"], 32.0)
        self.assertEqual(daily[0]["native_templow"], 24.0)

        # Backward-compatible path (no end_datetime)
        hourly = ent._async_forecast_hourly()
        self.assertEqual(len(hourly), 2)
        for h in hourly:
            self.assertNotIn("native_templow", h)
        self.assertEqual(hourly[0]["native_temperature"], 24.0)  # 05:00 trough
        self.assertEqual(hourly[1]["native_temperature"], 32.0)  # 14:00 peak

    def test_weather_hourly_densification_and_two_hr_anchor(self) -> None:
        hass = HomeAssistant()
        entry = ConfigEntry(entry_id="abc123", title="Singapore")
        coord = coord_mod.SgWeatherAqCoordinator(
            hass,
            _StubClient(lambda _ep: {}),
            name="Singapore",
            latitude=1.35,
            longitude=103.82,
        )
        sgt = timezone(timedelta(hours=8))
        ref_now = datetime(2026, 12, 26, 17, 30, tzinfo=sgt)
        coord.data = api.SgWeatherAqData(
            two_hour_forecast="Light Rain",
            reference_time=ref_now,
            hourly_forecast=[
                api.ForecastPeriod(
                    datetime="2026-12-26T12:00:00+08:00",
                    end_datetime="2026-12-26T18:00:00+08:00",
                    condition="sunny",
                    native_text="Fair",
                    native_code="FA",
                    temp_high=32.0,
                    temp_low=24.0,
                ),
                api.ForecastPeriod(
                    datetime="2026-12-26T18:00:00+08:00",
                    end_datetime="2026-12-27T06:00:00+08:00",
                    condition="sunny",
                    native_text="Fair",
                    native_code="FA",
                    temp_high=32.0,
                    temp_low=24.0,
                ),
            ],
        )
        ent = weather_mod.SgWeatherEntity(coord, entry)
        hourly = ent._async_forecast_hourly()

        # 17:00 -> 05:00 next day = 13 hourly slots
        self.assertEqual(len(hourly), 13)
        self.assertEqual(hourly[0]["datetime"], "2026-12-26T17:00:00+08:00")
        self.assertEqual(hourly[1]["datetime"], "2026-12-26T18:00:00+08:00")
        self.assertEqual(hourly[2]["datetime"], "2026-12-26T19:00:00+08:00")

        # First 2 hours (17:00 and 18:00) anchored to two_hour_forecast ("Light Rain")
        self.assertEqual(hourly[0]["condition"], "rainy")
        self.assertEqual(hourly[1]["condition"], "rainy")
        # 19:00+ uses regional "Fair" re-evaluated for night -> "clear-night"
        self.assertEqual(hourly[2]["condition"], "clear-night")
        # Smooth diurnal decline from 17:00 to 05:00 trough (24.0)
        self.assertGreater(hourly[0]["native_temperature"], hourly[2]["native_temperature"])
        self.assertEqual(hourly[-1]["native_temperature"], 24.0)

    async def test_coordinator_auth_error_triggers_reauth(self) -> None:
        hass = HomeAssistant()

        def raise_auth(_ep: str):
            raise api.SgAuthError("HTTP 401")

        coord = coord_mod.SgWeatherAqCoordinator(
            hass,
            _StubClient(raise_auth),
            name="Singapore",
            latitude=1.35,
            longitude=103.82,
        )
        with self.assertRaises(ConfigEntryAuthFailed):
            await coord._async_update_data()

    async def test_coordinator_night_cold_start_skips_uv_and_evicts_stale(self) -> None:
        hass = HomeAssistant()
        hass.states = types.SimpleNamespace(
            get=lambda eid: types.SimpleNamespace(state="below_horizon")
            if eid == "sun.sun"
            else None
        )

        # Simulate nighttime (23:00 SGT = 15:00 UTC)
        t0 = datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc)
        orig_utcnow = dt_util.utcnow
        dt_util.utcnow = lambda: t0
        try:
            def ok_payload(ep: str):
                if ep == const.EP_AIR_TEMPERATURE:
                    return {
                        "code": 0,
                        "data": {
                            "stations": [
                                {
                                    "id": "S1",
                                    "name": "Central",
                                    "location": {"latitude": 1.35, "longitude": 103.82},
                                }
                            ],
                            "readings": [
                                {
                                    "timestamp": "2026-12-26T23:00:00+08:00",
                                    "data": [{"stationId": "S1", "value": 26.5}],
                                }
                            ],
                        },
                    }
                return {"code": 0, "data": {}}

            stub = _StubClient(ok_payload)
            coord = coord_mod.SgWeatherAqCoordinator(
                hass, stub, name="Singapore", latitude=1.35, longitude=103.82
            )
            data = await coord._async_update_data()
            self.assertNotIn(const.EP_UV, stub.called_endpoints)
            self.assertEqual(data.temperature.value, 26.5)
            self.assertEqual(data.uv_index, 0.0)
            self.assertEqual(data.reference_time, t0)

            # Advance 3 hours (> MAX_AGE_FAST = 2h) and fail all endpoints -> UpdateFailed
            coord.client = _StubClient(
                lambda _ep: (_ for _ in ()).throw(api.SgApiError("down"))
            )
            dt_util.utcnow = lambda: t0 + timedelta(hours=3)
            with self.assertRaises(UpdateFailed):
                await coord._async_update_data()
        finally:
            dt_util.utcnow = orig_utcnow

    async def test_diagnostics_redacts_secrets(self) -> None:
        hass = HomeAssistant()
        entry = ConfigEntry(
            entry_id="e1",
            title="Singapore",
            data={
                "name": "Singapore",
                "latitude": 1.3521,
                "longitude": 103.8198,
                "api_key": "secret-key",
            },
            options={"api_key": "secret-key-2", "region": "east"},
        )
        coord = coord_mod.SgWeatherAqCoordinator(
            hass,
            _StubClient(lambda _ep: {}),
            name="Singapore",
            latitude=1.35,
            longitude=103.82,
        )
        coord.data = api.SgWeatherAqData(
            area="Bedok",
            region="east",
            uv_index=0.0,
            temperature=api.StationReading(
                value=29.5,
                station_id="S108",
                station_name="Marina Barrage",
                distance_km=1.42,
                timestamp="2026-12-30T15:00:00+08:00",
            ),
        )
        entry.runtime_data = coord

        diag = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
        self.assertEqual(diag["entry"]["data"]["api_key"], "**REDACTED**")
        self.assertEqual(diag["entry"]["data"]["latitude"], "**REDACTED**")
        self.assertEqual(diag["entry"]["data"]["longitude"], "**REDACTED**")
        self.assertEqual(diag["entry"]["options"]["api_key"], "**REDACTED**")
        self.assertEqual(diag["coordinator"]["data"]["area"], "Bedok")
        temp_diag = diag["coordinator"]["data"]["temperature"]
        self.assertEqual(temp_diag["value"], 29.5)
        self.assertEqual(temp_diag["station_id"], "**REDACTED**")
        self.assertEqual(temp_diag["station_name"], "**REDACTED**")
        self.assertEqual(temp_diag["distance_km"], "**REDACTED**")


if __name__ == "__main__":
    unittest.main()
