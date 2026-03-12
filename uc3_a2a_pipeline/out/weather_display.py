"""
ASPICE Traceability Header
--------------------------
Software Unit ID: WeatherDisplay
Requirement IDs: [UI-03]
"""

from __future__ import annotations

import streamlit as st

from models import ErrorMessage, FormattedWeatherDisplay


class WeatherDisplay:
    """Renders formatted weather data and errors using Streamlit."""

    # REQ_REF: UI-03 | DESC: Display current weather and forecast in a visually appealing format.
    def render_weather(self, formatted: FormattedWeatherDisplay) -> None:
        st.subheader(formatted.title)
        st.success(formatted.current_summary)
        columns = st.columns(len(formatted.metrics))
        for column, metric in zip(columns, formatted.metrics):
            label, value = metric.split(": ", maxsplit=1)
            column.metric(label=label, value=value)

        st.markdown("### 5-Day Forecast")
        for item in formatted.forecast_items:
            with st.container(border=True):
                st.write(f"**{item.title}**")
                st.write(item.subtitle)

    def render_error(self, error_message: ErrorMessage) -> None:
        retry_hint = " You may retry the request." if error_message.retry_available else ""
        st.error(f"{error_message.title}: {error_message.detail}{retry_hint}")
