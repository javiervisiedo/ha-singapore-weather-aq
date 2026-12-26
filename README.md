# Singapore Weather & Air Quality (`data.gov.sg`) for Home Assistant

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=javiervisiedo&repository=ha-singapore-weather-aq&category=integration)
[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=sg_weather_aq)

A Home Assistant (**2025.4.0+**) custom integration that pulls real-time weather observations, forecasts, UV index, and regional air quality (PM2.5, PSI, PM10, O₃, NO₂, SO₂, CO) for Singapore from the official **NEA / `data.gov.sg` v2 Real-Time API**.

## Features

- **Location-aware (no manual station IDs):** Uses your Home Assistant coordinates (or any Singapore lat/lon) to automatically pick the nearest NEA reporting station per metric (temperature, humidity, rainfall, wind speed, wind direction), the nearest 2-hour planning area, and the nearest air quality region (`north`, `south`, `east`, `west`, `central`).
- **Sliding-window rate limiting & staggered caching:** Respects `data.gov.sg` v2's 10-second rolling limits (**5 req / 10.5s** unauthenticated, **10 req / 10.5s** with an API key) shared across all configured locations, performs a single `Retry-After`-aware retry on HTTP 429, staggers slow-endpoint TTLs (`55–63 min`), and evicts overly stale cache entries so entities properly become `unavailable` during prolonged outages.
- **Native Home Assistant `weather` entity (`SingleCoordinatorWeatherEntity`):** Live-updating condition (day/night aware), temperature, humidity, wind speed & bearing, UV index (automatically `0` overnight when NEA stops publishing UV), plus `FORECAST_DAILY` (4-day outlook) and `FORECAST_HOURLY` (24-hour regional periods with time-of-day temperature estimation).
- **16 typed sensors** with proper `device_class`, `state_class` (including `MEASUREMENT_ANGLE` for wind direction and `ENUM` for Air Quality Band), `suggested_display_precision`, and full entity translations.
- **Diagnostics & Re-authentication:** Built-in `diagnostics.py` (with API key and coordinates redacted) and automatic re-auth flow if a configured API key is rejected (`HTTP 401/403`).

## Entities Created

| Platform | Entity | Source Endpoint | Unit / Values |
| :--- | :--- | :--- | :--- |
| `weather` | Singapore Weather | `two-hr-forecast`, `twenty-four-hr-forecast`, `four-day-outlook`, stations | Native HA weather + live forecasts |
| `sensor` | PM2.5 (1-Hour) | `pm25` | `µg/m³` (+ NEA band attr) |
| `sensor` | PM2.5 (24-Hour) | `psi` | `µg/m³` |
| `sensor` | PM10 (24-Hour) | `psi` | `µg/m³` |
| `sensor` | PSI (24-Hour) | `psi` | AQI (+ NEA band attr) |
| `sensor` | Air Quality Band | `psi` | Enum: `Good`, `Moderate`, `Unhealthy`, `Very Unhealthy`, `Hazardous` |
| `sensor` | Ozone (8-Hour Max) | `psi` | `µg/m³` |
| `sensor` | NO₂ (1-Hour Max) | `psi` | `µg/m³` |
| `sensor` | SO₂ (24-Hour) | `psi` | `µg/m³` |
| `sensor` | CO (8-Hour Max) | `psi` | `mg/m³` |
| `sensor` | Temperature | `air-temperature` | `°C` |
| `sensor` | Humidity | `relative-humidity` | `%` |
| `sensor` | Rainfall (5-Min) | `rainfall` | `mm` |
| `sensor` | Wind Speed | `wind-speed` | `kn` (auto-convertible in HA) |
| `sensor` | Wind Direction | `wind-direction` | `°` (`MEASUREMENT_ANGLE`) |
| `sensor` | UV Index | `uv` | `UV index` (+ WHO band attr, `0` overnight) |
| `sensor` | 2-Hour Forecast | `two-hr-forecast` | NEA forecast text |

## Requirements

- **Home Assistant `2025.4.0` or newer**
- Zero external Python dependencies (uses HA Core + Python stdlib only)

## Installation

### Home Assistant Marketplace / HACS (Custom Repository)
1. Open **Settings > Marketplace** (or HACS on HA ≤ 2026.10) and add `https://github.com/javiervisiedo/ha-singapore-weather-aq` as a custom **Integration**.
2. Download the integration and restart Home Assistant (**Settings > System > Restart**).
3. Go to **Settings > Devices & Services > Add Integration** and search for **Singapore Weather & Air Quality (data.gov.sg)**.

### Manual Installation
1. Copy `custom_components/sg_weather_aq` into your Home Assistant `/config/custom_components/` directory.
2. Restart Home Assistant, then add the integration under **Settings > Devices & Services**.

## Configuration Options

- **Location Name:** Friendly name for the device/entities (default: `Singapore`).
- **Latitude / Longitude:** Pre-filled from your Home Assistant Home zone if inside Singapore (`1.1–1.55°N, 103.5–104.5°E`).
- **Air Quality Region:** `Auto (nearest region)` or override to `North`, `South`, `East`, `West`, or `Central`.
- **2-Hour Forecast Planning Area (Options):** `auto` (nearest planning area) or pick any NEA planning area from the dropdown.
- **Update Interval:** Polling cadence for real-time station observations (`5`–`60` minutes; default `15`).
- **data.gov.sg API Key (optional, password-masked):** Free key from [data.gov.sg](https://data.gov.sg) passed via `x-api-key` for higher rate limits. Validated on save.

## Diagnostics

Download diagnostics from the device page (**Settings > Devices & Services > Singapore Weather & Air Quality > Download diagnostics**) to inspect cache timestamps, nearest station resolution, and latest parsed payloads. Your API key and coordinates are automatically redacted.

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
