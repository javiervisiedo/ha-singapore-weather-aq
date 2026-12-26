"""The Singapore Weather & Air Quality (data.gov.sg) integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_NAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SgDataGovClient
from .const import (
    CONF_API_KEY,
    CONF_AREA,
    CONF_REGION,
    CONF_SCAN_INTERVAL,
    DEFAULT_LATITUDE,
    DEFAULT_LONGITUDE,
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
)
from .coordinator import SgWeatherAqCoordinator

PLATFORMS: list[Platform] = [Platform.WEATHER, Platform.SENSOR]

type SgWeatherAqConfigEntry = ConfigEntry[SgWeatherAqCoordinator]


def get_shared_client(
    hass: HomeAssistant, api_key: str | None
) -> SgDataGovClient:
    """Return a shared SgDataGovClient per API key so entries share rate limits."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    clients: dict[str, SgDataGovClient] = domain_data.setdefault("clients", {})
    key = (api_key or "").strip()
    client = clients.get(key)
    if client is None:
        session = async_get_clientsession(hass)
        client = SgDataGovClient(session, api_key=key or None)
        clients[key] = client
    return client


async def async_setup_entry(
    hass: HomeAssistant, entry: SgWeatherAqConfigEntry
) -> bool:
    """Set up Singapore Weather & Air Quality from a config entry."""
    api_key = entry.options.get(CONF_API_KEY, entry.data.get(CONF_API_KEY))
    scan_interval = entry.options.get(
        CONF_SCAN_INTERVAL,
        entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MINUTES),
    )
    preferred_area = entry.options.get(CONF_AREA, entry.data.get(CONF_AREA)) or None
    preferred_region = (
        entry.options.get(CONF_REGION, entry.data.get(CONF_REGION)) or None
    )

    client = get_shared_client(hass, api_key)
    coordinator = SgWeatherAqCoordinator(
        hass,
        client,
        name=entry.data.get(CONF_NAME, DEFAULT_NAME),
        latitude=float(entry.data.get(CONF_LATITUDE, DEFAULT_LATITUDE)),
        longitude=float(entry.data.get(CONF_LONGITUDE, DEFAULT_LONGITUDE)),
        preferred_area=preferred_area,
        preferred_region=preferred_region,
        scan_interval_minutes=int(scan_interval),
    )

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: SgWeatherAqConfigEntry
) -> None:
    """Reload integration when options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: SgWeatherAqConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
