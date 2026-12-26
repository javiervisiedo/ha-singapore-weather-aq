"""Unit tests for Singapore Weather & Air Quality (data.gov.sg) parsers."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import types
import unittest

# Load const.py and api.py directly without requiring homeassistant/aiohttp installed locally
ROOT = Path(__file__).resolve().parents[1]
PKG_DIR = ROOT / "custom_components" / "sg_weather_aq"

if "aiohttp" not in sys.modules:
    aiohttp_stub = types.ModuleType("aiohttp")
    aiohttp_stub.ClientSession = object
    aiohttp_stub.ClientError = Exception
    aiohttp_stub.ClientTimeout = lambda total=15: total
    sys.modules["aiohttp"] = aiohttp_stub

pkg = types.ModuleType("sg_weather_aq")
pkg.__path__ = [str(PKG_DIR)]
sys.modules["sg_weather_aq"] = pkg

for mod_name in ("const", "api"):
    spec = importlib.util.spec_from_file_location(
        f"sg_weather_aq.{mod_name}", PKG_DIR / f"{mod_name}.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"sg_weather_aq.{mod_name}"] = mod
    spec.loader.exec_module(mod)

api = sys.modules["sg_weather_aq.api"]


class TestSgWeatherAqParsers(unittest.TestCase):
    """Test data.gov.sg v2 parsers and helpers."""

    def test_haversine_distance(self) -> None:
        # Changi Airport to Marina Bay is roughly 17-18 km
        dist = api.haversine_km(1.3644, 103.9915, 1.2834, 103.8607)
        self.assertGreater(dist, 16.0)
        self.assertLess(dist, 19.0)

    def test_map_nea_condition_day_and_night(self) -> None:
        self.assertEqual(api.map_nea_condition(text="Fair (Day)"), "sunny")
        self.assertEqual(
            api.map_nea_condition(text="Fair", is_night=True), "clear-night"
        )
        self.assertEqual(api.map_nea_condition(text="Light Rain"), "rainy")
        self.assertEqual(api.map_nea_condition(text="Heavy Rain"), "pouring")
        self.assertEqual(
            api.map_nea_condition(text="Heavy Thundery Showers with Gusty Winds"),
            "lightning-rainy",
        )
        self.assertEqual(api.map_nea_condition(code="TL"), "lightning-rainy")
        self.assertEqual(api.map_nea_condition(code="FN"), "clear-night")

    def test_bands(self) -> None:
        self.assertEqual(api.classify_psi_band(30), "Good")
        self.assertEqual(api.classify_psi_band(75), "Moderate")
        self.assertEqual(api.classify_psi_band(150), "Unhealthy")
        self.assertEqual(api.classify_psi_band(250), "Very Unhealthy")
        self.assertEqual(api.classify_psi_band(320), "Hazardous")
        self.assertIsNone(api.classify_psi_band(None))

        self.assertEqual(api.classify_pm25_band(12), "Normal")
        self.assertEqual(api.classify_pm25_band(80), "Elevated")
        self.assertEqual(api.classify_pm25_band(180), "High")
        self.assertEqual(api.classify_pm25_band(300), "Very High")

        self.assertEqual(api.classify_uv_band(2), "Low")
        self.assertEqual(api.classify_uv_band(5), "Moderate")
        self.assertEqual(api.classify_uv_band(7), "High")
        self.assertEqual(api.classify_uv_band(9), "Very High")
        self.assertEqual(api.classify_uv_band(12), "Extreme")

    def test_parse_nearest_station_reading(self) -> None:
        payload = {
            "code": 0,
            "data": {
                "stations": [
                    {
                        "id": "S109",
                        "name": "Ang Mo Kio Avenue 5",
                        "location": {"latitude": 1.3793, "longitude": 103.85},
                    },
                    {
                        "id": "S108",
                        "name": "Marina Barrage",
                        "location": {"latitude": 1.2799, "longitude": 103.8703},
                    },
                ],
                "readings": [
                    {
                        "timestamp": "2026-12-26T13:23:00+08:00",
                        "data": [
                            {"stationId": "S109", "value": 27.9},
                            {"stationId": "S108", "value": 29.1},
                        ],
                    }
                ],
            },
        }
        reading = api.parse_nearest_station_reading(payload, 1.285, 103.86)
        self.assertEqual(reading.station_id, "S108")
        self.assertEqual(reading.station_name, "Marina Barrage")
        self.assertEqual(reading.value, 29.1)
        self.assertIsNotNone(reading.distance_km)

    def test_parse_two_hr_forecast(self) -> None:
        payload = {
            "code": 0,
            "data": {
                "area_metadata": [
                    {
                        "name": "Ang Mo Kio",
                        "label_location": {"latitude": 1.375, "longitude": 103.839},
                    },
                    {
                        "name": "Bedok",
                        "label_location": {"latitude": 1.321, "longitude": 103.924},
                    },
                ],
                "items": [
                    {
                        "valid_period": {"text": "11.00 am to 1.00 pm"},
                        "forecasts": [
                            {"area": "Ang Mo Kio", "forecast": "Light Rain"},
                            {"area": "Bedok", "forecast": "Cloudy"},
                        ],
                    }
                ],
            },
        }
        area, fc, valid = api.parse_two_hr_forecast(payload, 1.324, 103.93)
        self.assertEqual(area, "Bedok")
        self.assertEqual(fc, "Cloudy")
        self.assertEqual(valid, "11.00 am to 1.00 pm")

    def test_parse_air_quality(self) -> None:
        pm25_payload = {
            "code": 0,
            "data": {
                "regionMetadata": [
                    {"name": "north", "labelLocation": {"latitude": 1.418, "longitude": 103.82}},
                    {"name": "central", "labelLocation": {"latitude": 1.357, "longitude": 103.82}},
                    {"name": "east", "labelLocation": {"latitude": 1.357, "longitude": 103.94}},
                ],
                "items": [
                    {
                        "timestamp": "2026-12-26T13:00:00+08:00",
                        "readings": {
                            "pm25_one_hourly": {"north": 5, "central": 7, "east": 6}
                        },
                    }
                ],
            },
        }
        psi_payload = {
            "code": 0,
            "data": {
                "regionMetadata": pm25_payload["data"]["regionMetadata"],
                "items": [
                    {
                        "timestamp": "2026-12-26T13:00:00+08:00",
                        "readings": {
                            "psi_twenty_four_hourly": {"north": 29, "central": 30, "east": 28},
                            "pm25_twenty_four_hourly": {"north": 7, "central": 8, "east": 6},
                            "pm10_twenty_four_hourly": {"north": 14, "central": 15, "east": 17},
                            "o3_eight_hour_max": {"north": 20, "central": 25, "east": 21},
                            "co_eight_hour_max": {"north": 0.4, "central": 0.5, "east": 0.3},
                            "so2_twenty_four_hourly": {"north": 3, "central": 4, "east": 5},
                            "no2_one_hour_max": {"north": 19, "central": 22, "east": 7},
                        },
                    }
                ],
            },
        }
        aq = api.parse_air_quality(pm25_payload, psi_payload, 1.355, 103.945)
        self.assertEqual(aq.region, "east")
        self.assertEqual(aq.pm25_1h, 6.0)
        self.assertEqual(aq.psi_24h, 28.0)
        self.assertEqual(aq.pm10_24h, 17.0)
        self.assertEqual(aq.co_8h_max, 0.3)

    def test_parse_uv_and_forecasts(self) -> None:
        uv_payload = {
            "code": 0,
            "data": {
                "records": [
                    {
                        "index": [
                            {"hour": "2026-12-26T12:00:00+08:00", "value": 2},
                            {"hour": "2026-12-26T11:00:00+08:00", "value": 1},
                        ]
                    }
                ]
            },
        }
        uv, ts = api.parse_uv_index(uv_payload)
        self.assertEqual(uv, 2.0)
        self.assertEqual(ts, "2026-12-26T12:00:00+08:00")

        fc24_payload = {
            "code": 0,
            "data": {
                "records": [
                    {
                        "general": {
                            "validPeriod": {"text": "12 PM 26 Dec to 12 PM 27 Dec"},
                            "temperature": {"high": 31, "low": 24},
                            "relativeHumidity": {"high": 95, "low": 60},
                            "wind": {"direction": "NE", "speed": {"low": 15, "high": 25}},
                            "forecast": {"code": "TL", "text": "Thundery Showers"},
                        },
                        "periods": [
                            {
                                "timePeriod": {
                                    "start": "2026-12-26T12:00:00+08:00",
                                    "text": "Midday to 6 pm",
                                },
                                "regions": {
                                    "central": {"code": "TL", "text": "Thundery Showers"}
                                },
                            }
                        ],
                    }
                ]
            },
        }
        gen, valid, periods = api.parse_twenty_four_hr_forecast(fc24_payload, "central")
        self.assertEqual(gen, "Thundery Showers")
        self.assertEqual(valid, "12 PM 26 Dec to 12 PM 27 Dec")
        self.assertEqual(len(periods), 1)
        self.assertEqual(periods[0].condition, "lightning-rainy")
        self.assertEqual(periods[0].wind_speed_kmh, 20.0)
        self.assertEqual(periods[0].wind_bearing, 45.0)

        fc4d_payload = {
            "code": 0,
            "data": {
                "records": [
                    {
                        "forecasts": [
                            {
                                "timestamp": "2026-12-27T00:00:00+08:00",
                                "day": "Sunday",
                                "forecast": {
                                    "code": "TL",
                                    "text": "Thundery Showers",
                                    "summary": "Late morning and afternoon thundery showers",
                                },
                                "temperature": {"high": 31, "low": 23},
                                "relativeHumidity": {"high": 95, "low": 65},
                                "wind": {"direction": "NE", "speed": {"low": 15, "high": 25}},
                            }
                        ]
                    }
                ]
            },
        }
        daily = api.parse_four_day_outlook(fc4d_payload)
        self.assertEqual(len(daily), 1)
        self.assertEqual(daily[0].condition, "lightning-rainy")
        self.assertEqual(daily[0].temp_high, 31.0)
        self.assertEqual(daily[0].temp_low, 23.0)


if __name__ == "__main__":
    unittest.main()
