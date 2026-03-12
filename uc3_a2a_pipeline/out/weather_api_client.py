"""
ASPICE Traceability Header
--------------------------
Software Unit ID: WeatherAPIClient
Requirement IDs: [FR-03, FR-05, FR-06]
"""

from __future__ import annotations

from datetime import datetime
from typing import Tuple

import requests

from models import (
    APIError,
    APIErrorInfo,
    APIKeyData,
    CurrentWeatherData,
    ForecastData,
    ForecastEntry,
    LocationData,
    LocationMode,
)


class WeatherAPIClient:
    """Calls weather service endpoints and parses current and forecast data."""

    CURRENT_URL = "https://api.openweathermap.org/data/2.5/weather"
    FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"
    TIMEOUT_SECONDS = 0.8

    # REQ_REF: FR-03 | DESC: Fetch current weather data using validated location and API key.
    # REQ_REF: FR-05 | DESC: Fetch 5-day forecast data.
    # REQ_REF: FR-06 | DESC: Handle API and network errors gracefully.
    def fetch_weather(self, location: LocationData, api_key: APIKeyData) -> Tuple[CurrentWeatherData, ForecastData]:
        if not api_key.api_key or len(api_key.api_key) != 64:
            raise APIError(
                APIErrorInfo(
                    code="INVALID_API_KEY_FORMAT",
                    message="Validated API key is malformed.",
                    details="WeatherAPIClient received an invalid API key payload.",
                    retry_available=False,
                )
            )

        params = self._build_params(location, api_key)
        current_payload = self._perform_request(self.CURRENT_URL, params)
        forecast_payload = self._perform_request(self.FORECAST_URL, params)

        return self._parse_current_weather(current_payload), self._parse_forecast(forecast_payload)

    def _build_params(self, location: LocationData, api_key: APIKeyData) -> dict:
        params = {"appid": api_key.api_key, "units": "metric"}
        if location.mode == LocationMode.CITY:
            params["q"] = location.city_name
        elif location.mode == LocationMode.COORDINATES and location.coordinates is not None:
            params["lat"] = location.coordinates.latitude
            params["lon"] = location.coordinates.longitude
        else:
            raise APIError(
                APIErrorInfo(
                    code="INVALID_LOCATION_PAYLOAD",
                    message="Location payload is invalid.",
                    details="LocationData did not satisfy expected city or coordinates mode.",
                    retry_available=False,
                )
            )
        return params

    def _perform_request(self, url: str, params: dict) -> dict:
        try:
            response = requests.get(url, params=params, timeout=self.TIMEOUT_SECONDS)
        except requests.RequestException as exc:
            raise APIError(
                APIErrorInfo(
                    code="NETWORK_ERROR",
                    message="Network error while calling weather service.",
                    details=str(exc),
                    retry_available=True,
                )
            ) from exc

        if response.status_code == 401:
            raise APIError(
                APIErrorInfo(
                    code="INVALID_API_KEY",
                    message="The provided API key is invalid or unauthorized.",
                    details=response.text,
                    retry_available=False,
                )
            )
        if response.status_code == 404:
            raise APIError(
                APIErrorInfo(
                    code="LOCATION_NOT_FOUND",
                    message="The requested location was not found.",
                    details=response.text,
                    retry_available=False,
                )
            )
        if response.status_code >= 400:
            raise APIError(
                APIErrorInfo(
                    code="WEATHER_API_ERROR",
                    message="Weather service returned an unexpected error.",
                    details=f"HTTP {response.status_code}: {response.text}",
                    retry_available=True,
                )
            )

        try:
            return response.json()
        except ValueError as exc:
            raise APIError(
                APIErrorInfo(
                    code="MALFORMED_API_PAYLOAD",
                    message="Weather service returned malformed data.",
                    details=str(exc),
                    retry_available=True,
                )
            ) from exc

    def _parse_current_weather(self, payload: dict) -> CurrentWeatherData:
        try:
            main = payload["main"]
            wind = payload.get("wind", {})
            weather = payload["weather"][0]
            location_label = payload.get("name") or "Selected Location"
            return CurrentWeatherData(
                temperature_c=float(main["temp"]),
                humidity_percent=int(main["humidity"]),
                wind_speed_mps=float(wind.get("speed", 0.0)),
                condition_text=str(weather.get("description", "Unknown")).title(),
                location_label=location_label,
            )
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise APIError(
                APIErrorInfo(
                    code="MALFORMED_CURRENT_WEATHER",
                    message="Unable to parse current weather data.",
                    details=str(exc),
                    retry_available=True,
                )
            ) from exc

    def _parse_forecast(self, payload: dict) -> ForecastData:
        try:
            forecast_list = payload["list"]
            selected_entries = forecast_list[:5]
            if len(selected_entries) != 5:
                raise ValueError("Forecast payload does not contain exactly 5 entries for display.")
            entries = []
            for item in selected_entries:
                main = item["main"]
                weather = item["weather"][0]
                wind = item.get("wind", {})
                timestamp = datetime.fromtimestamp(int(item["dt"]))
                entries.append(
                    ForecastEntry(
                        date_label=timestamp.strftime("%a %d %b"),
                        temperature_c=float(main["temp"]),
                        humidity_percent=int(main["humidity"]),
                        wind_speed_mps=float(wind.get("speed", 0.0)),
                        condition_text=str(weather.get("description", "Unknown")).title(),
                    )
                )
            return ForecastData(entries=entries)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise APIError(
                APIErrorInfo(
                    code="MALFORMED_FORECAST",
                    message="Unable to parse 5-day forecast data.",
                    details=str(exc),
                    retry_available=True,
                )
            ) from exc
