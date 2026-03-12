"""
ASPICE Traceability Header
--------------------------
Software Unit ID: WeatherDashboardApp
Requirement IDs: [FR-01, FR-02, FR-03, FR-04, FR-05, FR-06, FR-07, FR-08, UI-01, UI-02, UI-03, ER-01, ER-02, ER-03]
"""

from __future__ import annotations

import streamlit as st

from api_configuration import APIConfiguration
from data_formatter import DataFormatter
from error_handler import ErrorHandler
from location_input import LocationInput
from models import APIKeyData, ValidationError, ValidationErrorInfo
from weather_api_client import WeatherAPIClient
from weather_display import WeatherDisplay


def _initialize_state() -> None:
    if "validated_api_key" not in st.session_state:
        st.session_state["validated_api_key"] = ""


def _load_validated_api_key() -> APIKeyData:
    stored_key = st.session_state.get("validated_api_key", "")
    if len(stored_key) != 64:
        raise ValidationError(
            ValidationErrorInfo(
                code="INVALID_API_KEY_FORMAT",
                message="A valid saved API key is required before fetching weather.",
                details="Use the Save API Key action after entering an exactly 64-character key.",
            )
        )
    return APIKeyData(api_key=stored_key)


def main() -> None:
    """Streamlit entry point."""

    st.set_page_config(page_title="Weather Dashboard Agent", layout="wide")
    _initialize_state()
    api_configuration = APIConfiguration()
    location_input = LocationInput()
    weather_api_client = WeatherAPIClient()
    data_formatter = DataFormatter()
    error_handler = ErrorHandler()
    weather_display = WeatherDisplay()

    st.title("Weather Dashboard Agent")
    st.caption("Enter a valid weather API key and request current weather with a 5-day forecast.")

    st.markdown("## API Configuration")
    api_key_value = st.text_input(
        "Weather API Key",
        value=st.session_state.get("validated_api_key", ""),
        type="password",
        help="Provide an exactly 64-character alphanumeric API key.",
    )
    if st.button("Save API Key"):
        try:
            validated_api_key = api_configuration.validate_and_store(api_key_value, st.session_state)
            st.success(f"API key saved for current runtime. Length: {len(validated_api_key.api_key)} characters.")
        except Exception as exc:
            weather_display.render_error(error_handler.to_error_message(exc))

    st.markdown("## Location Input")
    mode = st.radio("Select location mode", options=["city", "coordinates"], horizontal=True)

    city_name = None
    latitude = None
    longitude = None
    if mode == "city":
        city_name = st.text_input("City Name", help="Enter 1 to 100 characters using letters, spaces, hyphen, apostrophe, or period.")
    else:
        coordinate_columns = st.columns(2)
        latitude = coordinate_columns[0].number_input("Latitude", min_value=-90.0, max_value=90.0, value=0.0, step=0.1)
        longitude = coordinate_columns[1].number_input("Longitude", min_value=-180.0, max_value=180.0, value=0.0, step=0.1)

    if st.button("Fetch Weather"):
        try:
            validated_key = _load_validated_api_key()
            validated_location = location_input.build_location(
                mode=mode,
                city_name=city_name,
                latitude=latitude,
                longitude=longitude,
            )
            with st.spinner("Loading weather dashboard..."):
                current_weather, forecast_data = weather_api_client.fetch_weather(validated_location, validated_key)
            formatted_weather = data_formatter.format_weather(current_weather, forecast_data)
            weather_display.render_weather(formatted_weather)
        except Exception as exc:
            weather_display.render_error(error_handler.to_error_message(exc))


if __name__ == "__main__":
    main()
