"""Shared entity helpers for Singapore Weather & Air Quality (data.gov.sg)."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

from .const import DOMAIN, MANUFACTURER


def build_device_info(entry_id: str, location_name: str) -> DeviceInfo:
    """Build shared DeviceInfo for all entities in a config entry."""
    clean_name = location_name.strip()
    if not clean_name or clean_name.lower() == "singapore":
        device_name = "Singapore Weather & Air Quality"
    else:
        device_name = f"Singapore Weather ({clean_name})"

    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        name=device_name,
        manufacturer=MANUFACTURER,
        model="NEA Real-Time Weather & Air Quality",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url="https://data.gov.sg",
    )
