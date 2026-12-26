"""Config flow for Singapore Weather & Air Quality (data.gov.sg)."""

from __future__ import annotations

from collections.abc import Mapping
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

from . import get_shared_client
from .api import SgApiError, SgAuthError, SgRateLimitError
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
    EP_TWO_HR_FORECAST,
    MAX_SCAN_INTERVAL_MINUTES,
    MIN_SCAN_INTERVAL_MINUTES,
    REGIONS,
    SG_LAT_MAX,
    SG_LAT_MIN,
    SG_LON_MAX,
    SG_LON_MIN,
)

REGION_OPTIONS = ["auto", *REGIONS]

API_KEY_SELECTOR = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
)

REGION_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=REGION_OPTIONS,
        mode=selector.SelectSelectorMode.DROPDOWN,
        translation_key="region",
    )
)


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

            client = get_shared_client(self.hass, api_key or None)
            try:
                await client.fetch_endpoint(EP_TWO_HR_FORECAST)
            except SgAuthError:
                errors["base"] = "invalid_auth"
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
        if not (
            SG_LAT_MIN <= default_lat <= SG_LAT_MAX
            and SG_LON_MIN <= default_lon <= SG_LON_MAX
        ):
            default_lat = DEFAULT_LATITUDE
            default_lon = DEFAULT_LONGITUDE

        data_schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
                vol.Required(CONF_LATITUDE, default=default_lat): vol.All(
                    vol.Coerce(float), vol.Range(min=SG_LAT_MIN, max=SG_LAT_MAX)
                ),
                vol.Required(CONF_LONGITUDE, default=default_lon): vol.All(
                    vol.Coerce(float), vol.Range(min=SG_LON_MIN, max=SG_LON_MAX)
                ),
                vol.Optional(CONF_REGION, default="auto"): REGION_SELECTOR,
                vol.Optional(
                    CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL_MINUTES
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(
                        min=MIN_SCAN_INTERVAL_MINUTES,
                        max=MAX_SCAN_INTERVAL_MINUTES,
                    ),
                ),
                vol.Optional(CONF_API_KEY, default=""): API_KEY_SELECTOR,
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=data_schema,
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication when data.gov.sg rejects the API key."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm updated or cleared API key during re-authentication."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()

        if user_input is not None:
            api_key = (user_input.get(CONF_API_KEY) or "").strip()
            client = get_shared_client(self.hass, api_key or None)
            try:
                await client.fetch_endpoint(EP_TWO_HR_FORECAST)
            except SgAuthError:
                errors["base"] = "invalid_auth"
            except SgRateLimitError:
                errors["base"] = "rate_limited"
            except SgApiError:
                errors["base"] = "cannot_connect"
            else:
                new_options = dict(reauth_entry.options)
                new_options[CONF_API_KEY] = api_key
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={CONF_API_KEY: api_key},
                    options=new_options,
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {vol.Optional(CONF_API_KEY, default=""): API_KEY_SELECTOR}
            ),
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
        errors: dict[str, str] = {}

        current_api_key = (
            self.config_entry.options.get(
                CONF_API_KEY, self.config_entry.data.get(CONF_API_KEY, "")
            )
            or ""
        )
        current_region = (
            self.config_entry.options.get(
                CONF_REGION, self.config_entry.data.get(CONF_REGION)
            )
            or "auto"
        )
        current_area = (
            self.config_entry.options.get(
                CONF_AREA, self.config_entry.data.get(CONF_AREA)
            )
            or "auto"
        )
        current_interval = self.config_entry.options.get(
            CONF_SCAN_INTERVAL,
            self.config_entry.data.get(
                CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MINUTES
            ),
        )

        if user_input is not None:
            new_api_key = (user_input.get(CONF_API_KEY) or "").strip()
            region_choice = user_input.get(CONF_REGION, "auto")
            area_choice = (user_input.get(CONF_AREA) or "").strip()
            preferred_area = (
                None if not area_choice or area_choice == "auto" else area_choice
            )

            # Validate connectivity/auth whenever the API key changed or is non-empty
            if new_api_key != current_api_key or new_api_key:
                client = get_shared_client(self.hass, new_api_key or None)
                try:
                    await client.fetch_endpoint(EP_TWO_HR_FORECAST)
                except SgAuthError:
                    errors["base"] = "invalid_auth"
                except SgRateLimitError:
                    errors["base"] = "rate_limited"
                except SgApiError:
                    errors["base"] = "cannot_connect"

            if not errors:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_API_KEY: new_api_key,
                        CONF_AREA: preferred_area,
                        CONF_REGION: (
                            None if region_choice == "auto" else region_choice
                        ),
                        CONF_SCAN_INTERVAL: int(
                            user_input.get(
                                CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MINUTES
                            )
                        ),
                    },
                )

        available_areas: list[str] = []
        runtime_data = getattr(self.config_entry, "runtime_data", None)
        if runtime_data is not None:
            available_areas = runtime_data.available_areas

        if available_areas:
            area_options = ["auto", *available_areas]
            if current_area not in area_options:
                area_options.append(current_area)
            area_field: Any = selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=area_options,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    custom_value=True,
                )
            )
        else:
            area_field = selector.TextSelector()

        options_schema = vol.Schema(
            {
                vol.Optional(CONF_REGION, default=current_region): REGION_SELECTOR,
                vol.Optional(CONF_AREA, default=current_area): area_field,
                vol.Optional(
                    CONF_SCAN_INTERVAL, default=current_interval
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(
                        min=MIN_SCAN_INTERVAL_MINUTES,
                        max=MAX_SCAN_INTERVAL_MINUTES,
                    ),
                ),
                vol.Optional(
                    CONF_API_KEY, default=current_api_key
                ): API_KEY_SELECTOR,
            }
        )

        return self.async_show_form(
            step_id="init",
            data_schema=options_schema,
            errors=errors,
        )
