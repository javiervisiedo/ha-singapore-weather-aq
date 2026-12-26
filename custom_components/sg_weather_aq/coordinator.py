"""DataUpdateCoordinator for Singapore Weather & Air Quality (data.gov.sg)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    SgApiError,
    SgAuthError,
    SgDataGovClient,
    SgRateLimitError,
    SgWeatherAqData,
    extract_two_hr_areas,
    map_nea_condition,
    parse_air_quality,
    parse_four_day_outlook,
    parse_iso_datetime,
    parse_nearest_station_reading,
    parse_twenty_four_hr_forecast,
    parse_two_hr_forecast,
    parse_uv_index,
)
from .const import (
    DOMAIN,
    EP_AIR_TEMPERATURE,
    EP_FOUR_DAY_OUTLOOK,
    EP_PM25,
    EP_PSI,
    EP_RAINFALL,
    EP_RELATIVE_HUMIDITY,
    EP_TWENTY_FOUR_HR_FORECAST,
    EP_TWO_HR_FORECAST,
    EP_UV,
    EP_WIND_DIRECTION,
    EP_WIND_SPEED,
    MAX_AGE_FAST,
    MAX_AGE_SLOW,
    MAX_AGE_TWO_HR,
    TTL_SLOW_ENDPOINTS,
    TTL_TWO_HR_FORECAST,
)

_LOGGER = logging.getLogger(__name__)

FAST_ENDPOINTS = (
    EP_AIR_TEMPERATURE,
    EP_RELATIVE_HUMIDITY,
    EP_RAINFALL,
    EP_WIND_SPEED,
    EP_WIND_DIRECTION,
)

SLOW_ENDPOINTS = (
    EP_PM25,
    EP_PSI,
    EP_UV,
    EP_TWENTY_FOUR_HR_FORECAST,
    EP_FOUR_DAY_OUTLOOK,
)

UV_STALE_NIGHT_THRESHOLD = timedelta(hours=2)


class SgWeatherAqCoordinator(DataUpdateCoordinator[SgWeatherAqData]):
    """Coordinator with tiered caching, staleness eviction, and auth handling."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: SgDataGovClient,
        *,
        name: str,
        latitude: float,
        longitude: float,
        preferred_area: str | None = None,
        preferred_region: str | None = None,
        scan_interval_minutes: int = 15,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{name}",
            update_interval=timedelta(minutes=scan_interval_minutes),
        )
        self.client = client
        self.location_name = name
        self.latitude = latitude
        self.longitude = longitude
        self.preferred_area = preferred_area
        self.preferred_region = preferred_region
        self._cache: dict[str, dict[str, Any]] = {}
        self._cache_timestamps: dict[str, datetime] = {}

    @property
    def available_areas(self) -> list[str]:
        """Return sorted planning areas from the cached two-hour forecast."""
        return extract_two_hr_areas(self._cache.get(EP_TWO_HR_FORECAST))

    @property
    def cache_timestamps(self) -> dict[str, str]:
        """Return ISO-formatted cache timestamps for diagnostics."""
        return {
            ep: ts.isoformat() for ep, ts in sorted(self._cache_timestamps.items())
        }

    def _is_stale(self, endpoint: str, ttl: timedelta, now: datetime) -> bool:
        last = self._cache_timestamps.get(endpoint)
        if last is None or endpoint not in self._cache:
            return True
        return (now - last) >= ttl

    def _max_age_for(self, endpoint: str) -> timedelta:
        if endpoint in FAST_ENDPOINTS:
            return MAX_AGE_FAST
        if endpoint == EP_TWO_HR_FORECAST:
            return MAX_AGE_TWO_HR
        return MAX_AGE_SLOW

    def _evict_expired_cache(self, now: datetime) -> None:
        """Purge cached endpoints whose age exceeds their max-staleness window."""
        expired = [
            ep
            for ep, ts in list(self._cache_timestamps.items())
            if (now - ts) > self._max_age_for(ep)
        ]
        for ep in expired:
            self._cache.pop(ep, None)
            self._cache_timestamps.pop(ep, None)
            _LOGGER.debug("Evicted stale cached payload for endpoint '%s'", ep)

    async def _refresh_endpoint(self, endpoint: str, now: datetime) -> bool:
        """Fetch an endpoint and update cache; returns True on success."""
        try:
            self._cache[endpoint] = await self.client.fetch_endpoint(endpoint)
            self._cache_timestamps[endpoint] = now
            return True
        except SgAuthError as err:
            raise ConfigEntryAuthFailed(
                f"data.gov.sg rejected the configured API key: {err}"
            ) from err
        except SgRateLimitError as err:
            _LOGGER.warning("%s; keeping cached data if available", err)
            return False
        except SgApiError as err:
            _LOGGER.warning("Failed to refresh %s: %s", endpoint, err)
            return False

    async def _async_update_data(self) -> SgWeatherAqData:
        """Fetch real-time observations and stale forecast/AQ endpoints concurrently."""
        now = dt_util.utcnow()
        is_night = self._is_night()
        endpoints_to_fetch: list[str] = list(FAST_ENDPOINTS)

        if self._is_stale(EP_TWO_HR_FORECAST, TTL_TWO_HR_FORECAST, now):
            endpoints_to_fetch.append(EP_TWO_HR_FORECAST)

        for ep in SLOW_ENDPOINTS:
            # At night, skip cold-start UV fetch since UV resolves to 0.0 overnight
            if ep == EP_UV and is_night and EP_UV not in self._cache:
                continue
            if self._is_stale(ep, TTL_SLOW_ENDPOINTS[ep], now):
                endpoints_to_fetch.append(ep)

        results = await asyncio.gather(
            *(self._refresh_endpoint(ep, now) for ep in endpoints_to_fetch),
            return_exceptions=True,
        )

        any_success = False
        for res in results:
            if isinstance(res, BaseException):
                raise res
            if res:
                any_success = True

        self._evict_expired_cache(now)

        fast_present = any(ep in self._cache for ep in FAST_ENDPOINTS)
        if not any_success and (not self._cache or not fast_present):
            raise UpdateFailed(
                "Unable to fetch fresh data from data.gov.sg and cached observations have expired"
            )

        area, two_hr_text, two_hr_valid = parse_two_hr_forecast(
            self._cache.get(EP_TWO_HR_FORECAST),
            self.latitude,
            self.longitude,
            self.preferred_area,
        )
        aq = parse_air_quality(
            self._cache.get(EP_PM25),
            self._cache.get(EP_PSI),
            self.latitude,
            self.longitude,
            self.preferred_region,
        )
        region = aq.region or "central"
        fc24_text, fc24_valid, hourly = parse_twenty_four_hr_forecast(
            self._cache.get(EP_TWENTY_FOUR_HR_FORECAST),
            region,
            now=now,
        )
        daily = parse_four_day_outlook(self._cache.get(EP_FOUR_DAY_OUTLOOK))
        uv_val, uv_ts = parse_uv_index(self._cache.get(EP_UV))

        if is_night:
            uv_dt = parse_iso_datetime(uv_ts)
            if uv_val is None or uv_dt is None or (now - uv_dt) > UV_STALE_NIGHT_THRESHOLD:
                uv_val = 0.0

        condition = map_nea_condition(text=two_hr_text or fc24_text, is_night=is_night)

        return SgWeatherAqData(
            area=area,
            region=region,
            condition=condition,
            two_hour_forecast=two_hr_text,
            two_hour_valid_period=two_hr_valid,
            twenty_four_hour_forecast=fc24_text,
            twenty_four_hour_valid_period=fc24_valid,
            temperature=parse_nearest_station_reading(
                self._cache.get(EP_AIR_TEMPERATURE), self.latitude, self.longitude
            ),
            humidity=parse_nearest_station_reading(
                self._cache.get(EP_RELATIVE_HUMIDITY), self.latitude, self.longitude
            ),
            rainfall=parse_nearest_station_reading(
                self._cache.get(EP_RAINFALL), self.latitude, self.longitude
            ),
            wind_speed=parse_nearest_station_reading(
                self._cache.get(EP_WIND_SPEED), self.latitude, self.longitude
            ),
            wind_direction=parse_nearest_station_reading(
                self._cache.get(EP_WIND_DIRECTION), self.latitude, self.longitude
            ),
            uv_index=uv_val,
            uv_timestamp=uv_ts,
            air_quality=aq,
            hourly_forecast=hourly,
            daily_forecast=daily,
            reference_time=now,
        )

    def _is_night(self) -> bool:
        """Check whether the sun is currently below the horizon."""
        sun_state = self.hass.states.get("sun.sun")
        if sun_state is not None:
            return sun_state.state == "below_horizon"
        local_hour = dt_util.now().hour
        return local_hour < 7 or local_hour >= 19
