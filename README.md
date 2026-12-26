# Singapore Weather & Air Quality (`data.gov.sg`) for Home Assistant

A Home Assistant custom integration that pulls real-time weather observations, forecasts, UV index, and regional air quality (PM2.5, PSI, PM10, O₃, NO₂, SO₂, CO) for Singapore from the official **NEA / `data.gov.sg` v2 Real-Time API**.

## Features

- **Location-aware (no manual station IDs):** Uses your Home Assistant coordinates (or any Singapore lat/lon) to automatically pick the nearest NEA reporting station per metric (temperature, humidity, rainfall, wind speed, wind direction), the nearest 2-hour planning area, and the nearest air quality region (`north`, `south`, `east`, `west`, `central`).
- **Rate-limit resilient:** Uses tiered caching (real-time observations every 15 min by default; 2-hour forecast every 30 min; 24-hour/4-day forecasts, PM2.5, PSI, and UV every 60 min), sequential request pacing, optional `x-api-key` support, and graceful retention of cached data on transient HTTP 429s.
- **Native Home Assistant `weather` entity:** Current condition (day/night aware), temperature, humidity, wind speed & bearing, UV index, plus `FORECAST_DAILY` (4-day outlook) and `FORECAST_HOURLY` (24-hour regional periods).
- **16 typed sensors** with proper `device_class`, `state_class`, and NEA descriptor bands (`Good`/`Moderate`/`Unhealthy`, `Normal`/`Elevated`, UV bands).

## Entities Created

| Platform | Entity | Source Endpoint | Unit / Values |
| :--- | :--- | :--- | :--- |
| `weather` | Singapore Weather | `two-hr-forecast`, `twenty-four-hr-forecast`, `four-day-outlook`, stations | Native HA weather + forecasts |
| `sensor` | PM2.5 (1-Hour) | `pm25` | `µg/m³` (+ NEA band attr) |
| `sensor` | PM2.5 (24-Hour) | `psi` | `µg/m³` |
| `sensor` | PM10 (24-Hour) | `psi` | `µg/m³` |
| `sensor` | PSI (24-Hour) | `psi` | AQI (+ NEA band attr) |
| `sensor` | Air Quality Band | `psi` | `Good`, `Moderate`, `Unhealthy`, ... |
| `sensor` | Ozone (8-Hour Max) | `psi` | `µg/m³` |
| `sensor` | NO₂ (1-Hour Max) | `psi` | `µg/m³` |
| `sensor` | SO₂ (24-Hour) | `psi` | `µg/m³` |
| `sensor` | CO (8-Hour Max) | `psi` | `mg/m³` |
| `sensor` | Temperature | `air-temperature` | `°C` |
| `sensor` | Humidity | `relative-humidity` | `%` |
| `sensor` | Rainfall (5-Min) | `rainfall` | `mm` |
| `sensor` | Wind Speed | `wind-speed` | `kn` (auto-convertible in HA) |
| `sensor` | Wind Direction | `wind-direction` | `°` |
| `sensor` | UV Index | `uv` | `UV index` (+ WHO band attr) |
| `sensor` | 2-Hour Forecast | `two-hr-forecast` | NEA forecast text |

## Installation

### Manual Installation
1. Copy `custom_components/sg_weather_aq` into your Home Assistant `/config/custom_components/` directory.
2. Restart Home Assistant (**Settings > System > Restart**).
3. Go to **Settings > Devices & Services > Add Integration** and search for **Singapore Weather & Air Quality (data.gov.sg)**.

### Home Assistant Marketplace / HACS (Custom Repository)
1. Push this repository to GitHub.
2. Open **Settings > Marketplace** (or HACS on HA ≤ 2026.10), add this repository as a custom **Integration**, and download it.
3. Restart Home Assistant, then add the integration under **Settings > Devices & Services**.

## Configuration Options

- **Location Name:** Friendly name for the device/entities (default: `Singapore`).
- **Latitude / Longitude:** Pre-filled from your Home Assistant Home zone if inside Singapore.
- **Air Quality Region:** `auto` (nearest region) or override to `north`, `south`, `east`, `west`, or `central`.
- **Update Interval:** Polling cadence for real-time station observations (`5`–`60` minutes; default `15`).
- **data.gov.sg API Key (optional):** Free key from [data.gov.sg](https://data.gov.sg) passed via `x-api-key` for higher rate limits.

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
