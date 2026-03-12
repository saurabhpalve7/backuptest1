import pytest

from data_formatter import DataFormatter
from models import CurrentWeatherData, ForecastEntry, ForecastData, FormattedWeatherDisplay


def _make_valid_current(**overrides):
    data = {
        "temperature_c": 21.5,
        "humidity_percent": 64,
        "wind_speed_mps": 3.2,
        "condition_text": "Partly cloudy",
        "location_label": "Berlin",
    }
    data.update(overrides)
    return CurrentWeatherData(**data)


def _make_valid_forecast_entry(index=1, **overrides):
    data = {
        "date_label": f"Day {index}",
        "temperature_c": 20.0 + index,
        "humidity_percent": 50 + index,
        "wind_speed_mps": 2.0 + (index * 0.1),
        "condition_text": f"Condition {index}",
    }
    data.update(overrides)
    return ForecastEntry(**data)


def _make_valid_forecast(**overrides):
    data = {
        "entries": [_make_valid_forecast_entry(i) for i in range(1, 6)],
    }
    data.update(overrides)
    return ForecastData(**data)


@pytest.mark.requirement("FR-04")
def test_format_weather_returns_display_with_current_and_five_forecast_entries():
    formatter = DataFormatter()
    current = _make_valid_current()
    forecast = _make_valid_forecast()

    result = formatter.format_weather(current, forecast)

    assert isinstance(result, FormattedWeatherDisplay)
    assert isinstance(result.title, str)
    assert result.title.strip() != ""
    assert isinstance(result.current_summary, str)
    assert result.current_summary.strip() != ""
    assert isinstance(result.metrics, list)
    assert len(result.metrics) <= 10
    assert isinstance(result.forecast_items, list)
    assert len(result.forecast_items) == 5

    for item in result.forecast_items:
        assert isinstance(item.title, str)
        assert item.title.strip() != ""
        assert isinstance(item.subtitle, str)
        assert item.subtitle.strip() != ""


@pytest.mark.requirement("FR-04")
def test_format_weather_current_summary_contains_current_weather_condition():
    formatter = DataFormatter()
    current = _make_valid_current(
        temperature_c=18.0,
        humidity_percent=72,
        wind_speed_mps=4.5,
        condition_text="Sunny",
        location_label="Munich",
    )
    forecast = _make_valid_forecast()

    result = formatter.format_weather(current, forecast)

    summary_lower = result.current_summary.lower()
    assert "sunny" in summary_lower


@pytest.mark.requirement("FR-04")
def test_format_weather_metrics_or_summary_present_temperature_humidity_and_wind_information():
    formatter = DataFormatter()
    current = _make_valid_current(
        temperature_c=23.4,
        humidity_percent=55,
        wind_speed_mps=6.7,
        condition_text="Clear",
        location_label="Hamburg",
    )
    forecast = _make_valid_forecast()

    result = formatter.format_weather(current, forecast)

    combined_text = " ".join(
        [result.title, result.current_summary] + list(result.metrics)
    ).lower()

    assert ("23.4" in combined_text) or ("23" in combined_text)
    assert ("55" in combined_text) or ("55%" in combined_text)
    assert ("6.7" in combined_text) or ("6" in combined_text)
    assert ("clear" in combined_text) or ("condition" in combined_text) or ("weather" in combined_text)


@pytest.mark.requirement("FR-08")
def test_format_weather_uses_readable_units_in_output_text():
    formatter = DataFormatter()
    current = _make_valid_current(
        temperature_c=19.8,
        humidity_percent=61,
        wind_speed_mps=5.4,
        condition_text="Rain",
        location_label="Cologne",
    )
    forecast = _make_valid_forecast()

    result = formatter.format_weather(current, forecast)

    all_text = " ".join(
        [result.title, result.current_summary] + list(result.metrics) +
        [item.title for item in result.forecast_items] +
        [item.subtitle for item in result.forecast_items]
    )

    assert "°C" in all_text
    assert "%" in all_text
    assert "m/s" in all_text


@pytest.mark.requirement("FR-08")
def test_format_weather_forecast_entries_are_human_readable_and_non_empty():
    formatter = DataFormatter()
    current = _make_valid_current()
    forecast = _make_valid_forecast()

    result = formatter.format_weather(current, forecast)

    assert len(result.forecast_items) == 5
    for item in result.forecast_items:
        assert item.title.strip() != ""
        assert item.subtitle.strip() != ""
        assert len(item.title.strip()) >= 1
        assert len(item.subtitle.strip()) >= 1


@pytest.mark.requirement("FR-08")
def test_format_weather_forecast_output_preserves_all_five_input_entries():
    formatter = DataFormatter()
    current = _make_valid_current()
    forecast = _make_valid_forecast(
        entries=[
            _make_valid_forecast_entry(1, date_label="Mon", condition_text="Sunny"),
            _make_valid_forecast_entry(2, date_label="Tue", condition_text="Cloudy"),
            _make_valid_forecast_entry(3, date_label="Wed", condition_text="Rain"),
            _make_valid_forecast_entry(4, date_label="Thu", condition_text="Windy"),
            _make_valid_forecast_entry(5, date_label="Fri", condition_text="Snow"),
        ]
    )

    result = formatter.format_weather(current, forecast)

    rendered_text = " ".join(
        [item.title for item in result.forecast_items] +
        [item.subtitle for item in result.forecast_items]
    ).lower()

    assert len(result.forecast_items) == 5
    for token in ["mon", "tue", "wed", "thu", "fri"]:
        assert token in rendered_text


@pytest.mark.requirement("FR-04")
def test_format_weather_rejects_current_weather_with_missing_mandatory_field():
    formatter = DataFormatter()
    forecast = _make_valid_forecast()

    with pytest.raises(Exception):
        current = CurrentWeatherData(
            temperature_c=21.0,
            humidity_percent=50,
            wind_speed_mps=3.0,
            condition_text="Cloudy",
        )
        formatter.format_weather(current, forecast)


@pytest.mark.requirement("FR-04")
def test_format_weather_rejects_current_weather_with_humidity_out_of_range():
    formatter = DataFormatter()
    forecast = _make_valid_forecast()

    with pytest.raises(Exception):
        current = _make_valid_current(humidity_percent=101)
        formatter.format_weather(current, forecast)


@pytest.mark.requirement("FR-04")
def test_format_weather_rejects_current_weather_with_negative_wind_speed():
    formatter = DataFormatter()
    forecast = _make_valid_forecast()

    with pytest.raises(Exception):
        current = _make_valid_current(wind_speed_mps=-0.1)
        formatter.format_weather(current, forecast)


@pytest.mark.requirement("FR-08")
def test_format_weather_rejects_current_weather_with_empty_condition_text():
    formatter = DataFormatter()
    forecast = _make_valid_forecast()

    with pytest.raises(Exception):
        current = _make_valid_current(condition_text="")
        formatter.format_weather(current, forecast)


@pytest.mark.requirement("FR-08")
def test_format_weather_rejects_forecast_with_less_than_five_entries():
    formatter = DataFormatter()
    current = _make_valid_current()

    with pytest.raises(Exception):
        forecast = ForecastData(
            entries=[
                _make_valid_forecast_entry(1),
                _make_valid_forecast_entry(2),
                _make_valid_forecast_entry(3),
                _make_valid_forecast_entry(4),
            ]
        )
        formatter.format_weather(current, forecast)


@pytest.mark.requirement("FR-08")
def test_format_weather_rejects_forecast_with_more_than_five_entries():
    formatter = DataFormatter()
    current = _make_valid_current()

    with pytest.raises(Exception):
        forecast = ForecastData(
            entries=[
                _make_valid_forecast_entry(1),
                _make_valid_forecast_entry(2),
                _make_valid_forecast_entry(3),
                _make_valid_forecast_entry(4),
                _make_valid_forecast_entry(5),
                _make_valid_forecast_entry(6),
            ]
        )
        formatter.format_weather(current, forecast)


@pytest.mark.requirement("FR-08")
def test_format_weather_rejects_malformed_forecast_entry():
    formatter = DataFormatter()
    current = _make_valid_current()

    with pytest.raises(Exception):
        bad_entry = ForecastEntry(
            date_label="Bad Day",
            temperature_c=17.0,
            humidity_percent=-1,
            wind_speed_mps=2.0,
            condition_text="Cloudy",
        )
        forecast = ForecastData(
            entries=[
                _make_valid_forecast_entry(1),
                _make_valid_forecast_entry(2),
                bad_entry,
                _make_valid_forecast_entry(4),
                _make_valid_forecast_entry(5),
            ]
        )
        formatter.format_weather(current, forecast)


@pytest.mark.requirement("FR-08")
def test_format_weather_rejects_extra_fields_in_models():
    formatter = DataFormatter()

    with pytest.raises(Exception):
        current = CurrentWeatherData(
            temperature_c=22.0,
            humidity_percent=45,
            wind_speed_mps=3.5,
            condition_text="Clear",
            location_label="Stuttgart",
            unexpected_field="not allowed",
        )
        forecast = _make_valid_forecast()
        formatter.format_weather(current, forecast)