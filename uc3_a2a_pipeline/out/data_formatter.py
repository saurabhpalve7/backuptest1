"""
ASPICE Traceability Header
--------------------------
Software Unit ID: DataFormatter
Requirement IDs: [FR-04, FR-08]
"""

from __future__ import annotations

from models import CurrentWeatherData, ForecastData, FormattedForecastEntry, FormattedWeatherDisplay


class DataFormatter:
    """Formats weather payloads into readable display-ready text."""

    # REQ_REF: FR-04 | DESC: Display temperature, humidity, wind speed, and condition for current weather.
    # REQ_REF: FR-08 | DESC: Format weather data with appropriate units and readable text.
    def format_weather(self, current: CurrentWeatherData, forecast: ForecastData) -> FormattedWeatherDisplay:
        metrics = [
            f"Temperature: {current.temperature_c:.1f} °C",
            f"Humidity: {current.humidity_percent}%",
            f"Wind Speed: {current.wind_speed_mps:.1f} m/s",
            f"Condition: {current.condition_text}",
        ]
        forecast_items = [
            FormattedForecastEntry(
                title=entry.date_label,
                subtitle=(
                    f"{entry.condition_text} | Temp {entry.temperature_c:.1f} °C | "
                    f"Humidity {entry.humidity_percent}% | Wind {entry.wind_speed_mps:.1f} m/s"
                ),
            )
            for entry in forecast.entries
        ]
        return FormattedWeatherDisplay(
            title=f"Weather Dashboard - {current.location_label}",
            current_summary=f"Current condition: {current.condition_text}",
            metrics=metrics,
            forecast_items=forecast_items,
        )
