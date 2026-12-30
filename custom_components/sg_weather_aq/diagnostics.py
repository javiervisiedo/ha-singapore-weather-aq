"""Diagnostics support for Singapore Weather & Air Quality (data.gov.sg)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant

from . import SgWeatherAqConfigEntry
from .const import CONF_API_KEY

TO_REDACT = {
    CONF_API_KEY,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    "station_id",
    "station_name",
    "distance_km",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SgWeatherAqConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry with sensitive fields redacted."""
    coordinator = entry.runtime_data
    data = coordinator.data

    summary: dict[str, Any] = {}
    if data is not None:
        summary = async_redact_data(
            {
                "area": data.area,
                "region": data.region,
                "condition": data.condition,
                "two_hour_forecast": data.two_hour_forecast,
                "two_hour_valid_period": data.two_hour_valid_period,
                "twenty_four_hour_forecast": data.twenty_four_hour_forecast,
                "uv_index": data.uv_index,
                "uv_timestamp": data.uv_timestamp,
                "temperature": asdict(data.temperature),
                "humidity": asdict(data.humidity),
                "rainfall": asdict(data.rainfall),
                "wind_speed": asdict(data.wind_speed),
                "wind_direction": asdict(data.wind_direction),
                "air_quality": asdict(data.air_quality),
                "hourly_forecast_count": len(data.hourly_forecast),
                "daily_forecast_count": len(data.daily_forecast),
            },
            TO_REDACT,
        )

    return {
        "entry": {
            "title": entry.title,
            "version": entry.version,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "update_interval_seconds": (
                coordinator.update_interval.total_seconds()
                if coordinator.update_interval
                else None
            ),
            "cache_timestamps": coordinator.cache_timestamps,
            "data": summary,
        },
    }
