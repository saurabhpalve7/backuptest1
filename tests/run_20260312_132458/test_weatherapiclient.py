import pytest
import requests

from weatherapiclient import WeatherAPIClient
from models import APIKeyData, Coordinates, LocationData, LocationMode


def _assert_api_error_code(exc_info, expected_codes):
    err = exc_info.value
    assert err is not None
    assert hasattr(err, "info")
    assert hasattr(err.info, "code")
    assert err.info.code in expected_codes


def _valid_api_key():
    return APIKeyData(api_key="a" * 64)


def _city_location():
    return LocationData(mode=LocationMode.CITY, city_name="London", coordinates=None)


def _coord_location():
    return LocationData(
        mode=LocationMode.COORDINATES,
        city_name=None,
        coordinates=Coordinates(latitude=51.5074, longitude=-0.1278),
    )


@pytest.mark.requirement("FR-03")
def test_build_params_returns_city_query_for_city_mode():
    client = WeatherAPIClient()
    params = client._build_params(_city_location(), _valid_api_key())

    assert params["appid"] == "a" * 64
    assert params["units"] == "metric"
    assert params["q"] == "London"
    assert "lat" not in params
    assert "lon" not in params


@pytest.mark.requirement("FR-03")
def test_build_params_returns_coordinates_for_coordinate_mode():
    client = WeatherAPIClient()
    params = client._build_params(_coord_location(), _valid_api_key())

    assert params["appid"] == "a" * 64
    assert params["units"] == "metric"
    assert params["lat"] == pytest.approx(51.5074)
    assert params["lon"] == pytest.approx(-0.1278)
    assert "q" not in params


@pytest.mark.requirement("FR-06")
def test_perform_request_returns_json_for_success(monkeypatch):
    client = WeatherAPIClient()

    class FakeResponse:
        status_code = 200
        text = '{"ok": true}'

        def raise_for_status(self):
            return None

        def json(self):
            return {"ok": True, "name": "London"}

    def fake_get(*args, **kwargs):
        return FakeResponse()

    monkeypatch.setattr(requests, "get", fake_get)

    result = client._perform_request(
        "https://example.com/weather",
        {"q": "London", "appid": "a" * 64},
    )

    assert result == {"ok": True, "name": "London"}


@pytest.mark.requirement("FR-06")
def test_perform_request_raises_api_error_for_network_failure(monkeypatch):
    client = WeatherAPIClient()

    def fake_get(*args, **kwargs):
        raise requests.ConnectionError("network down")

    monkeypatch.setattr(requests, "get", fake_get)

    with pytest.raises(Exception) as exc_info:
        client._perform_request(
            "https://example.com/weather",
            {"q": "London", "appid": "a" * 64},
        )

    _assert_api_error_code(exc_info, {"NETWORK_ERROR"})


@pytest.mark.requirement("FR-06")
def test_perform_request_raises_api_error_for_malformed_json_response(monkeypatch):
    client = WeatherAPIClient()

    class FakeResponse:
        status_code = 200
        text = "not-json"

        def raise_for_status(self):
            return None

        def json(self):
            raise ValueError("malformed json")

    def fake_get(*args, **kwargs):
        return FakeResponse()

    monkeypatch.setattr(requests, "get", fake_get)

    with pytest.raises(Exception) as exc_info:
        client._perform_request(
            "https://example.com/weather",
            {"q": "London", "appid": "a" * 64},
        )

    _assert_api_error_code(exc_info, {"MALFORMED_API_PAYLOAD"})


@pytest.mark.requirement("FR-06")
def test_perform_request_raises_api_error_on_unauthorized_status(monkeypatch):
    client = WeatherAPIClient()

    class FakeResponse:
        status_code = 401
        text = "Invalid API key"

        def raise_for_status(self):
            raise requests.HTTPError("401 unauthorized")

        def json(self):
            return {"message": "Invalid API key"}

    def fake_get(*args, **kwargs):
        return FakeResponse()

    monkeypatch.setattr(requests, "get", fake_get)

    with pytest.raises(Exception) as exc_info:
        client._perform_request(
            "https://example.com/weather",
            {"q": "London", "appid": "a" * 64},
        )

    _assert_api_error_code(exc_info, {"UNAUTHORIZED", "INVALID_API_KEY"})


@pytest.mark.requirement("FR-06")
def test_perform_request_raises_api_error_on_not_found_status(monkeypatch):
    client = WeatherAPIClient()

    class FakeResponse:
        status_code = 404
        text = "city not found"

        def raise_for_status(self):
            raise requests.HTTPError("404 not found")

        def json(self):
            return {"message": "city not found"}

    def fake_get(*args, **kwargs):
        return FakeResponse()

    monkeypatch.setattr(requests, "get", fake_get)

    with pytest.raises(Exception) as exc_info:
        client._perform_request(
            "https://example.com/weather",
            {"q": "Unknown", "appid": "a" * 64},
        )

    _assert_api_error_code(exc_info, {"LOCATION_NOT_FOUND", "HTTP_ERROR"})


@pytest.mark.requirement("FR-06")
def test_perform_request_raises_api_error_on_generic_http_failure(monkeypatch):
    client = WeatherAPIClient()

    class FakeResponse:
        status_code = 500
        text = "server error"

        def raise_for_status(self):
            raise requests.HTTPError("500 server error")

        def json(self):
            return {"message": "server error"}

    def fake_get(*args, **kwargs):
        return FakeResponse()

    monkeypatch.setattr(requests, "get", fake_get)

    with pytest.raises(Exception) as exc_info:
        client._perform_request(
            "https://example.com/weather",
            {"q": "London", "appid": "a" * 64},
        )

    _assert_api_error_code(exc_info, {"HTTP_ERROR", "WEATHER_API_ERROR"})


@pytest.mark.requirement("FR-03")
def test_parse_current_weather_returns_model_for_valid_payload():
    client = WeatherAPIClient()
    payload = {
        "main": {"temp": 18.5, "humidity": 72},
        "wind": {"speed": 4.2},
        "weather": [{"description": "light rain"}],
        "name": "London",
    }

    result = client._parse_current_weather(payload)

    assert result.temperature_c == pytest.approx(18.5)
    assert result.humidity_percent == 72
    assert result.wind_speed_mps == pytest.approx(4.2)
    assert result.condition_text == "light rain"
    assert result.location_label == "London"


@pytest.mark.requirement("FR-06")
def test_parse_current_weather_raises_api_error_for_malformed_payload():
    client = WeatherAPIClient()
    payload = {
        "main": {"humidity": 72},
        "wind": {"speed": 4.2},
        "weather": [],
        "name": "London",
    }

    with pytest.raises(Exception) as exc_info:
        client._parse_current_weather(payload)

    _assert_api_error_code(exc_info, {"MALFORMED_CURRENT_WEATHER"})


@pytest.mark.requirement("FR-05")
def test_parse_forecast_returns_five_entries_for_valid_payload():
    client = WeatherAPIClient()
    payload = {
        "list": [
            {
                "dt_txt": "2024-01-01 12:00:00",
                "main": {"temp": 10.0, "humidity": 60},
                "wind": {"speed": 3.0},
                "weather": [{"description": "clear sky"}],
            },
            {
                "dt_txt": "2024-01-02 12:00:00",
                "main": {"temp": 11.0, "humidity": 61},
                "wind": {"speed": 3.1},
                "weather": [{"description": "few clouds"}],
            },
            {
                "dt_txt": "2024-01-03 12:00:00",
                "main": {"temp": 12.0, "humidity": 62},
                "wind": {"speed": 3.2},
                "weather": [{"description": "scattered clouds"}],
            },
            {
                "dt_txt": "2024-01-04 12:00:00",
                "main": {"temp": 13.0, "humidity": 63},
                "wind": {"speed": 3.3},
                "weather": [{"description": "broken clouds"}],
            },
            {
                "dt_txt": "2024-01-05 12:00:00",
                "main": {"temp": 14.0, "humidity": 64},
                "wind": {"speed": 3.4},
                "weather": [{"description": "light rain"}],
            },
        ]
    }

    result = client._parse_forecast(payload)

    assert len(result.entries) == 5
    assert result.entries[0].date_label
    assert result.entries[0].temperature_c == pytest.approx(10.0)
    assert result.entries[4].condition_text == "light rain"


@pytest.mark.requirement("FR-06")
def test_parse_forecast_raises_api_error_when_fewer_than_five_entries():
    client = WeatherAPIClient()
    payload = {
        "list": [
            {
                "dt_txt": "2024-01-01 12:00:00",
                "main": {"temp": 10.0, "humidity": 60},
                "wind": {"speed": 3.0},
                "weather": [{"description": "clear sky"}],
            },
            {
                "dt_txt": "2024-01-02 12:00:00",
                "main": {"temp": 11.0, "humidity": 61},
                "wind": {"speed": 3.1},
                "weather": [{"description": "few clouds"}],
            },
            {
                "dt_txt": "2024-01-03 12:00:00",
                "main": {"temp": 12.0, "humidity": 62},
                "wind": {"speed": 3.2},
                "weather": [{"description": "scattered clouds"}],
            },
            {
                "dt_txt": "2024-01-04 12:00:00",
                "main": {"temp": 13.0, "humidity": 63},
                "wind": {"speed": 3.3},
                "weather": [{"description": "broken clouds"}],
            },
        ]
    }

    with pytest.raises(Exception) as exc_info:
        client._parse_forecast(payload)

    _assert_api_error_code(exc_info, {"MALFORMED_FORECAST"})


@pytest.mark.requirement("FR-03")
def test_fetch_weather_returns_current_and_forecast_models(monkeypatch):
    client = WeatherAPIClient()

    current_payload = {
        "main": {"temp": 18.5, "humidity": 72},
        "wind": {"speed": 4.2},
        "weather": [{"description": "light rain"}],
        "name": "London",
    }
    forecast_payload = {
        "list": [
            {
                "dt_txt": "2024-01-01 12:00:00",
                "main": {"temp": 10.0, "humidity": 60},
                "wind": {"speed": 3.0},
                "weather": [{"description": "clear sky"}],
            },
            {
                "dt_txt": "2024-01-02 12:00:00",
                "main": {"temp": 11.0, "humidity": 61},
                "wind": {"speed": 3.1},
                "weather": [{"description": "few clouds"}],
            },
            {
                "dt_txt": "2024-01-03 12:00:00",
                "main": {"temp": 12.0, "humidity": 62},
                "wind": {"speed": 3.2},
                "weather": [{"description": "scattered clouds"}],
            },
            {
                "dt_txt": "2024-01-04 12:00:00",
                "main": {"temp": 13.0, "humidity": 63},
                "wind": {"speed": 3.3},
                "weather": [{"description": "broken clouds"}],
            },
            {
                "dt_txt": "2024-01-05 12:00:00",
                "main": {"temp": 14.0, "humidity": 64},
                "wind": {"speed": 3.4},
                "weather": [{"description": "light rain"}],
            },
        ]
    }

    calls = {"count": 0}

    def fake_perform_request(url, params):
        calls["count"] += 1
        if calls["count"] == 1:
            return current_payload
        return forecast_payload

    monkeypatch.setattr(client, "_perform_request", fake_perform_request)

    current, forecast = client.fetch_weather(_city_location(), _valid_api_key())

    assert current.location_label == "London"
    assert len(forecast.entries) == 5


@pytest.mark.requirement("FR-06")
def test_fetch_weather_raises_api_error_for_invalid_api_key_length():
    client = WeatherAPIClient()
    location = _city_location()

    with pytest.raises(Exception):
        invalid_api_key = APIKeyData(api_key="short")
        client.fetch_weather(location, invalid_api_key)