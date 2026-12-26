"""Unit tests for Singapore Weather & Air Quality (data.gov.sg) API client and parsers."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any
import unittest

from tests._ha_stubs import install_stubs

install_stubs()

import aiohttp  # noqa: E402
from custom_components.sg_weather_aq import api  # noqa: E402


class _FakeResponse:
    """Minimal async context-manager mock for aiohttp response."""

    def __init__(
        self,
        status: int = 200,
        payload: Any = None,
        headers: dict[str, str] | None = None,
        json_exc: Exception | None = None,
    ) -> None:
        self.status = status
        self._payload = payload
        self.headers = headers or {}
        self._json_exc = json_exc

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None

    async def json(self, content_type: str | None = None) -> Any:
        if self._json_exc is not None:
            raise self._json_exc
        return self._payload


class _FakeSession:
    """Sequence-driven mock aiohttp.ClientSession."""

    def __init__(self, responses: list[_FakeResponse]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, dict[str, str]]] = []

    def get(self, url: str, headers: dict[str, str], timeout: Any) -> _FakeResponse:
        self.calls.append((url, headers))
        return self._responses.pop(0)


class TestSgWeatherAqParsers(unittest.TestCase):
    """Test data.gov.sg v2 parsers and helpers."""

    def test_haversine_distance(self) -> None:
        dist = api.haversine_km(1.3644, 103.9915, 1.2834, 103.8607)
        self.assertGreater(dist, 16.0)
        self.assertLess(dist, 19.0)

    def test_dew_point_and_apparent_temperature(self) -> None:
        # Tropical Singapore baseline: 30°C, 80% RH
        self.assertEqual(api.compute_dew_point_c(30.0, 80.0), 26.2)
        self.assertEqual(api.compute_apparent_temperature_c(30.0, 80.0, 0.0), 37.2)
        # Wind lowers apparent temperature
        at_calm = api.compute_apparent_temperature_c(30.0, 80.0, 0.0)
        at_windy = api.compute_apparent_temperature_c(30.0, 80.0, 10.0)
        assert at_calm is not None and at_windy is not None
        self.assertLess(at_windy, at_calm)
        # Invalid / missing inputs return None safely
        self.assertIsNone(api.compute_dew_point_c(None, 80.0))
        self.assertIsNone(api.compute_dew_point_c(30.0, None))
        self.assertIsNone(api.compute_dew_point_c(30.0, 0.0))
        self.assertIsNone(api.compute_dew_point_c(30.0, -5.0))
        self.assertIsNone(api.compute_apparent_temperature_c(None, 80.0))
        self.assertIsNone(api.compute_apparent_temperature_c(30.0, 0.0))
        # Clamping RH > 100 behaves identically to 100%
        self.assertEqual(
            api.compute_dew_point_c(28.0, 120.0),
            api.compute_dew_point_c(28.0, 100.0),
        )

    def test_map_nea_condition_day_night_and_extended_codes(self) -> None:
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
        # Extended NEA codes
        self.assertEqual(api.map_nea_condition(code="DR"), "rainy")
        self.assertEqual(api.map_nea_condition(code="TS"), "lightning-rainy")
        self.assertEqual(api.map_nea_condition(code="STY"), "lightning-rainy")
        self.assertEqual(api.map_nea_condition(code="OC"), "cloudy")
        self.assertEqual(api.map_nea_condition(code="MI"), "fog")
        self.assertEqual(api.map_nea_condition(code="SW"), "windy")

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

    def test_parse_nearest_station_reading_picks_latest(self) -> None:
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
                        "timestamp": "2026-12-26T12:00:00+08:00",
                        "data": [{"stationId": "S108", "value": 27.0}],
                    },
                    {
                        "timestamp": "2026-12-26T13:23:00+08:00",
                        "data": [
                            {"stationId": "S109", "value": 27.9},
                            {"stationId": "S108", "value": 29.1},
                        ],
                    },
                ],
            },
        }
        reading = api.parse_nearest_station_reading(payload, 1.285, 103.86)
        self.assertEqual(reading.station_id, "S108")
        self.assertEqual(reading.value, 29.1)
        self.assertEqual(reading.timestamp, "2026-12-26T13:23:00+08:00")

    def test_parse_uv_index_ascending_and_descending(self) -> None:
        ascending = {
            "code": 1,
            "data": {
                "records": [
                    {
                        "index": [
                            {"hour": "2026-12-26T07:00:00+08:00", "value": 0},
                            {"hour": "2026-12-26T10:00:00+08:00", "value": 4},
                            {"hour": "2026-12-26T13:00:00+08:00", "value": 9},
                        ]
                    }
                ]
            },
        }
        val, ts = api.parse_uv_index(ascending)
        self.assertEqual(val, 9.0)
        self.assertEqual(ts, "2026-12-26T13:00:00+08:00")

        descending = {
            "code": 0,
            "data": {
                "records": [
                    {
                        "index": [
                            {"hour": "2026-12-26T14:00:00+08:00", "value": 7},
                            {"hour": "2026-12-26T11:00:00+08:00", "value": 5},
                        ]
                    }
                ]
            },
        }
        val2, ts2 = api.parse_uv_index(descending)
        self.assertEqual(val2, 7.0)
        self.assertEqual(ts2, "2026-12-26T14:00:00+08:00")

    def test_parse_four_day_outlook_date_str_and_summary(self) -> None:
        payload = {
            "code": 0,
            "data": {
                "records": [
                    {
                        "forecasts": [
                            {
                                "date": "2026-12-27",
                                "forecast": "Fair with isolated brief showers",
                                "summary": "Passing Showers",
                                "temperature": {"high": 32, "low": 24},
                                "relativeHumidity": {"high": 90, "low": 60},
                                "wind": {
                                    "direction": "VARIABLE",
                                    "speed": {"low": 10, "high": 20},
                                },
                            },
                            {
                                "timestamp": "2026-12-28T00:00:00+08:00",
                                "forecast": {
                                    "code": "TL",
                                    "text": "Thundery Showers",
                                    "summary": "Afternoon thundery showers",
                                },
                                "temperature": {"high": 31, "low": 23},
                                "wind": {
                                    "direction": "NE",
                                    "speed": {"low": 15, "high": 25},
                                },
                            },
                        ]
                    }
                ]
            },
        }
        daily = api.parse_four_day_outlook(payload)
        self.assertEqual(len(daily), 2)
        self.assertEqual(daily[0].datetime, "2026-12-27T00:00:00+08:00")
        self.assertEqual(daily[0].condition, "rainy")
        self.assertIsNone(daily[0].wind_bearing)  # VARIABLE -> None
        self.assertEqual(daily[1].condition, "lightning-rainy")
        self.assertEqual(daily[1].wind_bearing, 45.0)

    def test_parse_twenty_four_hr_forecast_filtering_and_night(self) -> None:
        sgt = timezone(timedelta(hours=8))
        now = datetime(2026, 12, 26, 15, 0, tzinfo=sgt)
        payload = {
            "code": 0,
            "data": {
                "records": [
                    {
                        "general": {
                            "validPeriod": {"text": "12 PM 26 Dec to 12 PM 27 Dec"},
                            "temperature": {"high": 32, "low": 24},
                            "relativeHumidity": {"high": 95, "low": 60},
                            "wind": {
                                "direction": "VARIABLE",
                                "speed": {"low": 10, "high": 20},
                            },
                            "forecast": {"code": "FA", "text": "Fair"},
                        },
                        "periods": [
                            {
                                # Expired period (end <= now) -> skipped
                                "time": {
                                    "start": "2026-12-26T06:00:00+08:00",
                                    "end": "2026-12-26T12:00:00+08:00",
                                },
                                "regions": {"central": "Fair"},
                            },
                            {
                                # Current afternoon period
                                "timePeriod": {
                                    "start": "2026-12-26T12:00:00+08:00",
                                    "end": "2026-12-26T18:00:00+08:00",
                                },
                                "regions": {"central": "Fair"},
                            },
                            {
                                # Overnight period -> Fair should map to clear-night
                                "validPeriod": {
                                    "start": "2026-12-26T22:00:00+08:00",
                                    "end": "2026-12-27T06:00:00+08:00",
                                },
                                "regions": {
                                    "central": {"code": "FA", "text": "Fair"}
                                },
                            },
                        ],
                    }
                ]
            },
        }
        gen, valid, periods = api.parse_twenty_four_hr_forecast(
            payload, "central", now=now
        )
        self.assertEqual(gen, "Fair")
        self.assertEqual(len(periods), 2)
        self.assertEqual(periods[0].condition, "sunny")
        self.assertEqual(periods[0].end_datetime, "2026-12-26T18:00:00+08:00")
        self.assertEqual(periods[1].condition, "clear-night")
        self.assertEqual(periods[1].end_datetime, "2026-12-27T06:00:00+08:00")
        self.assertIsNone(periods[0].wind_bearing)

    def test_extract_two_hr_areas(self) -> None:
        payload = {
            "data": {
                "area_metadata": [{"name": "Bedok"}, {"name": "Ang Mo Kio"}],
                "items": [],
            }
        }
        self.assertEqual(api.extract_two_hr_areas(payload), ["Ang Mo Kio", "Bedok"])


class TestSgDataGovClient(unittest.IsolatedAsyncioTestCase):
    """Test HTTP client status handling, retry-once 429, and sliding-window limiter."""

    async def test_code_0_and_code_1_succeed(self) -> None:
        session = _FakeSession(
            [
                _FakeResponse(200, {"code": 0, "errorMsg": None, "data": {"ok": 1}}),
                _FakeResponse(200, {"code": 1, "errorMsg": None, "data": {"ok": 2}}),
            ]
        )
        limiter = api.SlidingWindowRateLimiter(10, 10.5)
        client = api.SgDataGovClient(session, rate_limiter=limiter)
        r1 = await client.fetch_endpoint("pm25")
        r2 = await client.fetch_endpoint("uv")
        self.assertEqual(r1["data"]["ok"], 1)
        self.assertEqual(r2["data"]["ok"], 2)

    async def test_error_msg_and_bad_json_raise_api_error(self) -> None:
        session = _FakeSession(
            [
                _FakeResponse(
                    200, {"code": 0, "errorMsg": "bad query", "data": {"x": 1}}
                ),
                _FakeResponse(200, json_exc=ValueError("bad json")),
                _FakeResponse(200, {"code": 0, "data": "not-a-dict"}),
            ]
        )
        limiter = api.SlidingWindowRateLimiter(10, 10.5)
        client = api.SgDataGovClient(session, rate_limiter=limiter)
        for _ in range(3):
            with self.assertRaises(api.SgApiError):
                await client.fetch_endpoint("uv")

    async def test_401_and_403_raise_auth_error(self) -> None:
        session = _FakeSession([_FakeResponse(401), _FakeResponse(403)])
        limiter = api.SlidingWindowRateLimiter(10, 10.5)
        client = api.SgDataGovClient(session, api_key="bad", rate_limiter=limiter)
        with self.assertRaises(api.SgAuthError):
            await client.fetch_endpoint("pm25")
        with self.assertRaises(api.SgAuthError):
            await client.fetch_endpoint("pm25")
        self.assertEqual(session.calls[0][1]["x-api-key"], "bad")

    async def test_429_retries_once_with_retry_after_then_propagates(self) -> None:
        slept: list[float] = []

        async def fake_sleep(delay: float) -> None:
            slept.append(delay)

        # Retry succeeds
        session_ok = _FakeSession(
            [
                _FakeResponse(429, headers={"Retry-After": "3"}),
                _FakeResponse(200, {"code": 0, "data": {"ok": True}}),
            ]
        )
        limiter = api.SlidingWindowRateLimiter(10, 10.5, sleeper=fake_sleep)
        client_ok = api.SgDataGovClient(
            session_ok, rate_limiter=limiter, sleeper=fake_sleep
        )
        res = await client_ok.fetch_endpoint("psi")
        self.assertTrue(res["data"]["ok"])
        self.assertEqual(slept, [3.0])

        # Second 429 propagates with retry_after capped
        slept.clear()
        session_fail = _FakeSession(
            [
                _FakeResponse(429, headers={"Retry-After": "30"}),
                _FakeResponse(429, headers={"Retry-After": "7"}),
            ]
        )
        client_fail = api.SgDataGovClient(
            session_fail, rate_limiter=limiter, sleeper=fake_sleep
        )
        with self.assertRaises(api.SgRateLimitError) as ctx:
            await client_fail.fetch_endpoint("psi")
        self.assertEqual(slept, [12.0])  # capped at RATE_LIMIT_RETRY_MAX_SECONDS
        self.assertEqual(ctx.exception.retry_after, 7.0)

    async def test_sliding_window_rate_limiter_waits_only_when_full(self) -> None:
        now = [100.0]
        sleeps: list[float] = []

        async def fake_sleep(delay: float) -> None:
            sleeps.append(round(delay, 2))
            now[0] += delay

        limiter = api.SlidingWindowRateLimiter(
            max_requests=5,
            window_seconds=10.5,
            clock=lambda: now[0],
            sleeper=fake_sleep,
        )
        for _ in range(5):
            await limiter.acquire()
            now[0] += 0.1
        self.assertEqual(sleeps, [])

        # 6th request must wait until 100.0 + 10.5 = 110.5 (now is 100.5 -> wait 10.0s)
        await limiter.acquire()
        self.assertEqual(sleeps, [10.0])

    async def test_recent_response_deduplication(self) -> None:
        now = [100.0]
        session = _FakeSession(
            [
                _FakeResponse(200, {"code": 0, "data": {"seq": 1}}),
                _FakeResponse(200, {"code": 0, "data": {"seq": 2}}),
            ]
        )
        client = api.SgDataGovClient(
            session,
            clock=lambda: now[0],
            recent_ttl_seconds=30.0,
        )
        r1 = await client.fetch_endpoint("two-hr-forecast")
        now[0] += 5.0
        r2 = await client.fetch_endpoint("two-hr-forecast")
        self.assertEqual(r1["data"]["seq"], 1)
        self.assertEqual(r2["data"]["seq"], 1)
        self.assertEqual(len(session.calls), 1)

        # After TTL expires, fetches again
        now[0] += 30.0
        r3 = await client.fetch_endpoint("two-hr-forecast")
        self.assertEqual(r3["data"]["seq"], 2)
        self.assertEqual(len(session.calls), 2)


if __name__ == "__main__":
    unittest.main()
