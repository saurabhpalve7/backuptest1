# SWE.4 Unit Test Execution Results

**Run Session:** `run_20260312_132458`
**Timestamp:** `2026-03-12T12:31:02Z`
**Tests Directory:** `run_20260312_132458`

## Summary

| Total | Passed | Failed (Source Bug) | Failed (Test Error) | Skipped |
| 66 | 56 | 9 | 1 | 0 |

## Test Results

### Requirement: ER-01

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_to_error_message_invalid_api_key_maps_to_clear_api_error | Failed (Bug) | `AssertionError: assert 'API Error' == 'Invalid API Key'` |
| test_to_error_message_unknown_api_code_falls_back_to_generic_message | Failed (Bug) | `AssertionError: assert 'Service resp...tream failure' == 'Service resp...ped API error'` |

### Requirement: ER-02

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_to_error_message_location_not_found_maps_to_helpful_message | Failed (Bug) | `AssertionError: assert 'Validation Error' == 'Location Not Found'` |
| test_to_error_message_unknown_validation_code_falls_back_to_validation_error | Failed (Bug) | `AssertionError: assert 'Input failed...ation failure' == 'Input failed...nknown reason'` |

### Requirement: ER-03

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_to_error_message_unexpected_exception_maps_to_unexpected_error | Passed | - |
| test_to_error_message_network_error_enables_retry | Failed (Bug) | `AssertionError: assert 'API Error' == 'Network Error'` |

### Requirement: FR-01

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_validate_and_store_rejects_empty_input_after_trimming_and_does_not_store_output | Passed | - |
| test_validate_and_store_rejects_long_key_and_does_not_emit_validated_output | Passed | - |
| test_validate_and_store_rejects_internal_whitespace_even_if_trimmed_length_is_64 | Passed | - |
| test_validate_and_store_timeout_raises_timeout_code_and_does_not_store_output | Passed | - |
| test_apikeyinputdata_model_rejects_empty_input | Passed | - |
| test_apikeydata_model_rejects_short_length | Passed | - |
| test_apikeydata_model_rejects_long_length | Passed | - |
| test_validate_and_store_accepts_and_stores_valid_64_char_alphanumeric_key | Failed (Bug) | `models.ValidationError: API key must be exactly 64 alphanumeric characters.` |

### Requirement: FR-02

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_build_location_accepts_valid_city_mode_with_trimmed_city_name | Passed | - |
| test_build_location_accepts_valid_coordinates_mode | Passed | - |
| test_build_location_accepts_boundary_coordinate_values | Passed | - |

### Requirement: FR-03

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_build_params_returns_city_query_for_city_mode | Passed | - |
| test_build_params_returns_coordinates_for_coordinate_mode | Passed | - |
| test_parse_current_weather_returns_model_for_valid_payload | Failed (Bug) | `AssertionError: assert 'Light Rain' == 'light rain'` |
| test_fetch_weather_returns_current_and_forecast_models | Failed (Bug) | `models.APIError: Unable to parse 5-day forecast data.` |

### Requirement: FR-04

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_format_weather_returns_display_with_current_and_five_forecast_entries | Passed | - |
| test_format_weather_current_summary_contains_current_weather_condition | Passed | - |
| test_format_weather_metrics_or_summary_present_temperature_humidity_and_wind_information | Passed | - |
| test_format_weather_rejects_current_weather_with_missing_mandatory_field | Passed | - |
| test_format_weather_rejects_current_weather_with_humidity_out_of_range | Passed | - |
| test_format_weather_rejects_current_weather_with_negative_wind_speed | Passed | - |

### Requirement: FR-05

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_parse_forecast_returns_five_entries_for_valid_payload | Failed (Bug) | `models.APIError: Unable to parse 5-day forecast data.` |

### Requirement: FR-06

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_perform_request_returns_json_for_success | Passed | - |
| test_perform_request_raises_api_error_for_network_failure | Passed | - |
| test_perform_request_raises_api_error_for_malformed_json_response | Passed | - |
| test_perform_request_raises_api_error_on_unauthorized_status | Passed | - |
| test_perform_request_raises_api_error_on_not_found_status | Passed | - |
| test_perform_request_raises_api_error_on_generic_http_failure | Passed | - |
| test_parse_current_weather_raises_api_error_for_malformed_payload | Passed | - |
| test_parse_forecast_raises_api_error_when_fewer_than_five_entries | Passed | - |
| test_fetch_weather_raises_api_error_for_invalid_api_key_length | Passed | - |

### Requirement: FR-07

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_build_location_rejects_unsupported_mode | Passed | - |
| test_build_location_rejects_invalid_city_names[None] | Passed | - |
| test_build_location_rejects_invalid_city_names[] | Passed | - |
| test_build_location_rejects_invalid_city_names[   ] | Passed | - |
| test_build_location_rejects_invalid_city_names[Paris123] | Passed | - |
| test_build_location_rejects_invalid_city_names[AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA] | Passed | - |
| test_build_location_rejects_invalid_coordinates[None-10.0] | Passed | - |
| test_build_location_rejects_invalid_coordinates[10.0-None] | Passed | - |
| test_build_location_rejects_invalid_coordinates[91.0-10.0] | Passed | - |
| test_build_location_rejects_invalid_coordinates[-91.0-10.0] | Passed | - |
| test_build_location_rejects_invalid_coordinates[10.0-181.0] | Passed | - |
| test_build_location_rejects_invalid_coordinates[10.0--181.0] | Passed | - |
| test_build_location_rejects_invalid_coordinates[north-10.0] | Passed | - |
| test_build_location_rejects_invalid_coordinates[10.0-east] | Passed | - |
| test_build_location_rejects_missing_location_source_in_coordinates_mode | Passed | - |
| test_build_location_rejects_both_city_and_coordinates_active_in_city_mode | Failed (Test Error) | `Failed: DID NOT RAISE <class 'models.ValidationError'>` |

### Requirement: FR-08

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_format_weather_uses_readable_units_in_output_text | Passed | - |
| test_format_weather_forecast_entries_are_human_readable_and_non_empty | Passed | - |
| test_format_weather_forecast_output_preserves_all_five_input_entries | Passed | - |
| test_format_weather_rejects_current_weather_with_empty_condition_text | Passed | - |
| test_format_weather_rejects_forecast_with_less_than_five_entries | Passed | - |
| test_format_weather_rejects_forecast_with_more_than_five_entries | Passed | - |
| test_format_weather_rejects_malformed_forecast_entry | Passed | - |
| test_format_weather_rejects_extra_fields_in_models | Passed | - |

### Requirement: UI-01

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_validate_and_store_trims_surrounding_whitespace_before_validation_and_storage | Passed | - |
| test_validate_and_store_rejects_short_key_and_does_not_emit_validated_output | Passed | - |
| test_validate_and_store_rejects_non_alphanumeric_characters_and_does_not_store_output | Passed | - |
| test_apikeyinputdata_model_accepts_keyword_argument_for_non_empty_input | Passed | - |
| test_apikeydata_model_accepts_exactly_64_characters | Passed | - |

---

## Failure Details

### test_validate_and_store_accepts_and_stores_valid_64_char_alphanumeric_key (Req: FR-01)

- **Status**: Failed (Bug)

**Message:** `models.ValidationError: API key must be exactly 64 alphanumeric characters.`

<details><summary>Traceback</summary>

```python
@pytest.mark.requirement("FR-01")
    def test_validate_and_store_accepts_and_stores_valid_64_char_alphanumeric_key():
        component = _make_component()
        session_store = {}
        raw_api_key = VALID_API_KEY_MIXED
    
>       result = component.validate_and_store(raw_api_key, session_store)
                 ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

test_apiconfiguration.py:21: 
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 

self = <APIConfiguration.APIConfiguration object at 0x10464fc90>
raw_api_key = 'Ab12Cd34Ef56Gh78Ij90Kl12Mn34Op56Qr78St90Uv12Wx34Yz56Aa78Bb90'
session_store = {}

    def validate_and_store(self, raw_api_key: str, session_store: dict) -> APIKeyData:
        start_time = time.perf_counter()
        input_data = APIKeyInputData(api_key=raw_api_key)
        normalized_key = input_data.api_key.strip()
    
        if len(normalized_key) != 64 or not self.API_KEY_PATTERN.fullmatch(normalized_key):
>           raise ValidationError(
                ValidationErrorInfo(
                    code="INVALID_API_KEY_FORMAT",
                    message="API key must be exactly 64 alphanumeric characters.",
                    details="Trimmed API key failed exact-length or character-set validation.",
                )
            )
E           models.ValidationError: API key must be exactly 64 alphanumeric characters.

../../uc3_a2a_pipeline/out/api_configuration.py:29: ValidationError
```
</details>


### test_to_error_message_invalid_api_key_maps_to_clear_api_error (Req: ER-01)

- **Status**: Failed (Bug)

**Message:** `AssertionError: assert 'API Error' == 'Invalid API Key'
  
  - Invalid API Key
  + API Error`

<details><summary>Traceback</summary>

```python
handler = <errorhandler.ErrorHandler object at 0x1056a1290>

    @pytest.mark.requirement("ER-01")
    def test_to_error_message_invalid_api_key_maps_to_clear_api_error(handler):
        error = APIError(
            info=APIErrorInfo(
                code="invalid_api_key",
                message="API key is invalid or missing",
                details="Provide a valid API key",
                retry_available=False,
            )
        )
    
        result = handler.to_error_message(error)
    
>       assert result.title == "Invalid API Key"
E       AssertionError: assert 'API Error' == 'Invalid API Key'
E         
E         - Invalid API Key
E         + API Error

test_errorhandler.py:25: AssertionError
```
</details>


### test_to_error_message_location_not_found_maps_to_helpful_message (Req: ER-02)

- **Status**: Failed (Bug)

**Message:** `AssertionError: assert 'Validation Error' == 'Location Not Found'
  
  - Location Not Found
  + Validation Error`

<details><summary>Traceback</summary>

```python
handler = <errorhandler.ErrorHandler object at 0x104fcb590>

    @pytest.mark.requirement("ER-02")
    def test_to_error_message_location_not_found_maps_to_helpful_message(handler):
        error = ValidationError(
            info=ValidationErrorInfo(
                code="location_not_found",
                message="Location not found",
                details="Check the city name and try again",
            )
        )
    
        result = handler.to_error_message(error)
    
>       assert result.title == "Location Not Found"
E       AssertionError: assert 'Validation Error' == 'Location Not Found'
E         
E         - Location Not Found
E         + Validation Error

test_errorhandler.py:42: AssertionError
```
</details>


### test_to_error_message_network_error_enables_retry (Req: ER-03)

- **Status**: Failed (Bug)

**Message:** `AssertionError: assert 'API Error' == 'Network Error'
  
  - Network Error
  + API Error`

<details><summary>Traceback</summary>

```python
handler = <errorhandler.ErrorHandler object at 0x1056dcf50>

    @pytest.mark.requirement("ER-03")
    def test_to_error_message_network_error_enables_retry(handler):
        error = APIError(
            info=APIErrorInfo(
                code="network_error",
                message="Network connection failed",
                details="Please try again later",
                retry_available=True,
            )
        )
    
        result = handler.to_error_message(error)
    
>       assert result.title == "Network Error"
E       AssertionError: assert 'API Error' == 'Network Error'
E         
E         - Network Error
E         + API Error

test_errorhandler.py:60: AssertionError
```
</details>


### test_to_error_message_unknown_api_code_falls_back_to_generic_message (Req: ER-01)

- **Status**: Failed (Bug)

**Message:** `AssertionError: assert 'Service resp...tream failure' == 'Service resp...ped API error'
  
  Skipping 33 identical leading characters in diff, use -v to show
  - d API error
  + d API error Details: Opaque upstream failure`

<details><summary>Traceback</summary>

```python
handler = <errorhandler.ErrorHandler object at 0x1056e0810>

    @pytest.mark.requirement("ER-01")
    def test_to_error_message_unknown_api_code_falls_back_to_generic_message(handler):
        error = APIError(
            info=APIErrorInfo(
                code="unmapped_api_code",
                message="Service responded with an unmapped API error",
                details="Opaque upstream failure",
                retry_available=True,
            )
        )
    
        result = handler.to_error_message(error)
    
        assert result.title == "API Error"
>       assert result.detail == "Service responded with an unmapped API error"
E       AssertionError: assert 'Service resp...tream failure' == 'Service resp...ped API error'
E         
E         Skipping 33 identical leading characters in diff, use -v to show
E         - d API error
E         + d API error Details: Opaque upstream failure

test_errorhandler.py:79: AssertionError
```
</details>


### test_to_error_message_unknown_validation_code_falls_back_to_validation_error (Req: ER-02)

- **Status**: Failed (Bug)

**Message:** `AssertionError: assert 'Input failed...ation failure' == 'Input failed...nknown reason'
  
  Skipping 34 identical leading characters in diff, use -v to show
  - nown reason
  + nown reason Details: Unknown validation failure`

<details><summary>Traceback</summary>

```python
handler = <errorhandler.ErrorHandler object at 0x1056dd4d0>

    @pytest.mark.requirement("ER-02")
    def test_to_error_message_unknown_validation_code_falls_back_to_validation_error(handler):
        error = ValidationError(
            info=ValidationErrorInfo(
                code="unmapped_validation_code",
                message="Input failed validation for an unknown reason",
                details="Unknown validation failure",
            )
        )
    
        result = handler.to_error_message(error)
    
        assert result.title == "Validation Error"
>       assert result.detail == "Input failed validation for an unknown reason"
E       AssertionError: assert 'Input failed...ation failure' == 'Input failed...nknown reason'
E         
E         Skipping 34 identical leading characters in diff, use -v to show
E         - nown reason
E         + nown reason Details: Unknown validation failure

test_errorhandler.py:96: AssertionError
```
</details>


### test_build_location_rejects_both_city_and_coordinates_active_in_city_mode (Req: FR-07)

- **Status**: Failed (Test Error)

**Message:** `Failed: DID NOT RAISE <class 'models.ValidationError'>`

<details><summary>Traceback</summary>

```python
component = <locationinput.LocationInput object at 0x105718810>

    @pytest.mark.requirement("FR-07")
    def test_build_location_rejects_both_city_and_coordinates_active_in_city_mode(component):
>       with pytest.raises(ValidationError) as exc_info:
E       Failed: DID NOT RAISE <class 'models.ValidationError'>

test_locationinput.py:86: Failed
```
</details>


### test_parse_current_weather_returns_model_for_valid_payload (Req: FR-03)

- **Status**: Failed (Bug)

**Message:** `AssertionError: assert 'Light Rain' == 'light rain'
  
  - light rain
  ? ^     ^
  + Light Rain
  ? ^     ^`

<details><summary>Traceback</summary>

```python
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
>       assert result.condition_text == "light rain"
E       AssertionError: assert 'Light Rain' == 'light rain'
E         
E         - light rain
E         ? ^     ^
E         + Light Rain
E         ? ^     ^

test_weatherapiclient.py:228: AssertionError
```
</details>


### test_parse_forecast_returns_five_entries_for_valid_payload (Req: FR-05)

- **Status**: Failed (Bug)

**Message:** `models.APIError: Unable to parse 5-day forecast data.`

<details><summary>Traceback</summary>

```python
self = <weatherapiclient.WeatherAPIClient object at 0x104ee9cd0>
payload = {'list': [{'dt_txt': '2024-01-01 12:00:00', 'main': {'humidity': 60, 'temp': 10.0}, 'weather': [{'description': 'clear...2:00:00', 'main': {'humidity': 64, 'temp': 14.0}, 'weather': [{'description': 'light rain'}], 'wind': {'speed': 3.4}}]}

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
>               timestamp = datetime.fromtimestamp(int(item["dt"]))
                                                       ^^^^^^^^^^
E               KeyError: 'dt'

../../uc3_a2a_pipeline/out/weather_api_client.py:159: KeyError

The above exception was the direct cause of the following exception:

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
    
>       result = client._parse_forecast(payload)
                 ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

test_weatherapiclient.py:286: 
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 

self = <weatherapiclient.WeatherAPIClient object at 0x104ee9cd0>
payload = {'list': [{'dt_txt': '2024-01-01 12:00:00', 'main': {'humidity': 60, 'temp': 10.0}, 'weather': [{'description': 'clear...2:00:00', 'main': {'humidity': 64, 'temp': 14.0}, 'weather': [{'description': 'light rain'}], 'wind': {'speed': 3.4}}]}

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
>           raise APIError(
                APIErrorInfo(
                    code="MALFORMED_FORECAST",
                    message="Unable to parse 5-day forecast data.",
                    details=str(exc),
                    retry_available=True,
                )
            ) from exc
E           models.APIError: Unable to parse 5-day forecast data.

../../uc3_a2a_pipeline/out/weather_api_client.py:171: APIError
```
</details>


### test_fetch_weather_returns_current_and_forecast_models (Req: FR-03)

- **Status**: Failed (Bug)

**Message:** `models.APIError: Unable to parse 5-day forecast data.`

<details><summary>Traceback</summary>

```python
self = <weatherapiclient.WeatherAPIClient object at 0x1056e1210>
payload = {'list': [{'dt_txt': '2024-01-01 12:00:00', 'main': {'humidity': 60, 'temp': 10.0}, 'weather': [{'description': 'clear...2:00:00', 'main': {'humidity': 64, 'temp': 14.0}, 'weather': [{'description': 'light rain'}], 'wind': {'speed': 3.4}}]}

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
>               timestamp = datetime.fromtimestamp(int(item["dt"]))
                                                       ^^^^^^^^^^
E               KeyError: 'dt'

../../uc3_a2a_pipeline/out/weather_api_client.py:159: KeyError

The above exception was the direct cause of the following exception:

monkeypatch = <_pytest.monkeypatch.MonkeyPatch object at 0x1056e34d0>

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
    
>       current, forecast = client.fetch_weather(_city_location(), _valid_api_key())
                            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

test_weatherapiclient.py:387: 
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 
../../uc3_a2a_pipeline/out/weather_api_client.py:52: in fetch_weather
    return self._parse_current_weather(current_payload), self._parse_forecast(forecast_payload)
                                                         ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 

self = <weatherapiclient.WeatherAPIClient object at 0x1056e1210>
payload = {'list': [{'dt_txt': '2024-01-01 12:00:00', 'main': {'humidity': 60, 'temp': 10.0}, 'weather': [{'description': 'clear...2:00:00', 'main': {'humidity': 64, 'temp': 14.0}, 'weather': [{'description': 'light rain'}], 'wind': {'speed': 3.4}}]}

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
>           raise APIError(
                APIErrorInfo(
                    code="MALFORMED_FORECAST",
                    message="Unable to parse 5-day forecast data.",
                    details=str(exc),
                    retry_available=True,
                )
            ) from exc
E           models.APIError: Unable to parse 5-day forecast data.

../../uc3_a2a_pipeline/out/weather_api_client.py:171: APIError
```
</details>

