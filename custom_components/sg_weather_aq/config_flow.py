"""Config flow for Singapore Weather & Air Quality (data.gov.sg)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SgApiError, SgDataGovClient, SgRateLimitError
from .const import (
    CONF_API_KEY,
    CONF_REGION,
    CONF_SCAN_INTERVAL,
    DEFAULT_LATITUDE,
    DEFAULT_LONGITUDE,
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    EP_TWO_HR_FORECAST,
    MAX_SCAN_INTERVAL_MINUTES,
    MIN_SCAN_INTERVAL_MINUTES,
    REGIONS,
)

REGION_OPTIONS = ["auto", *REGIONS]


class SgWeatherAqConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Singapore Weather & Air Quality."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            name = user_input[CONF_NAME].strip() or DEFAULT_NAME
            lat = float(user_input[CONF_LATITUDE])
            lon = float(user_input[CONF_LONGITUDE])
            api_key = (user_input.get(CONF_API_KEY) or "").strip()
            region_choice = user_input.get(CONF_REGION, "auto")
            region = None if region_choice == "auto" else region_choice
            scan_interval = int(
                user_input.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MINUTES)
            )

            unique_id = f"{round(lat, 4)}_{round(lon, 4)}"
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()

            session = async_get_clientsession(self.hass)
            client = SgDataGovClient(session, api_key=api_key or None)
            try:
                await client.fetch_endpoint(EP_TWO_HR_FORECAST)
            except SgRateLimitError:
                errors["base"] = "rate_limited"
            except SgApiError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_NAME: name,
                        CONF_LATITUDE: lat,
                        CONF_LONGITUDE: lon,
                        CONF_API_KEY: api_key,
                        CONF_REGION: region,
                        CONF_SCAN_INTERVAL: scan_interval,
                    },
                )

        default_lat = self.hass.config.latitude or DEFAULT_LATITUDE
        default_lon = self.hass.config.longitude or DEFAULT_LONGITUDE
        # Fall back to Singapore center if HA's home location is outside Singapore
        if not (1.1 <= default_lat <= 1.5 and 103.5 <= default_lon <= 104.2):
            default_lat = DEFAULT_LATITUDE
            default_lon = DEFAULT_LONGITUDE

        data_schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
                vol.Required(CONF_LATITUDE, default=default_lat): vol.All(
                    vol.Coerce(float), vol.Range(min=1.1, max=1.55)
                ),
                vol.Required(CONF_LONGITUDE, default=default_lon): vol.All(
                    vol.Coerce(float), vol.Range(min=103.5, max=104.2)
                ),
                vol.Optional(CONF_REGION, default="auto"): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=REGION_OPTIONS,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(
                    CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL_MINUTES
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(
                        min=MIN_SCAN_INTERVAL_MINUTES,
                        max=MAX_SCAN_INTERVAL_MINUTES,
                    ),
                ),
                vol.Optional(CONF_API_KEY, default=""): str,
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=data_schema,
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> SgWeatherAqOptionsFlow:
        """Create the options flow."""
        return SgWeatherAqOptionsFlow()


class SgWeatherAqOptionsFlow(OptionsFlow):
    """Handle options flow for Singapore Weather & Air Quality."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the integration options."""
        if user_input is not None:
            region_choice = user_input.get(CONF_REGION, "auto")
            return self.async_create_entry(
                title="",
                data={
                    CONF_API_KEY: (user_input.get(CONF_API_KEY) or "").strip(),
                    CONF_REGION: None if region_choice == "auto" else region_choice,
                    CONF_SCAN_INTERVAL: int(
                        user_input.get(
                            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MINUTES
                        )
                    ),
                },
            )

        current_api_key = self.config_entry.options.get(
            CONF_API_KEY, self.config_entry.data.get(CONF_API_KEY, "")
        )
        current_region = (
            self.config_entry.options.get(
                CONF_REGION, self.config_entry.data.get(CONF_REGION)
            )
            or "auto"
        )
        current_interval = self.config_entry.options.get(
            CONF_SCAN_INTERVAL,
            self.config_entry.data.get(
                CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MINUTES
            ),
        )

        options_schema = vol.Schema(
            {
                vol.Optional(
                    CONF_REGION, default=current_region
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=REGION_OPTIONS,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(
                    CONF_SCAN_INTERVAL, default=current_interval
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(
                        min=MIN_SCAN_INTERVAL_MINUTES,
                        max=MAX_SCAN_INTERVAL_MINUTES,
                    ),
                ),
                vol.Optional(CONF_API_KEY, default=current_api_key): str,
            }
        )

        return self.async_show_form(step_id="init", data_schema=options_schema)
