"""Shared entity helpers for Singapore Weather & Air Quality (data.gov.sg)."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

from .const import DEFAULT_NAME, DOMAIN, MANUFACTURER


def build_device_info(entry_id: str, location_name: str) -> DeviceInfo:
    """Build shared DeviceInfo for all entities in a config entry."""
    clean_name = location_name.strip()
    device_name = clean_name or DEFAULT_NAME

    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        name=device_name,
        manufacturer=MANUFACTURER,
        model="NEA Real-Time Weather & Air Quality",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url="https://data.gov.sg",
    )
