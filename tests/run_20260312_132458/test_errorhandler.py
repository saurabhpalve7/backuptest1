import pytest

from errorhandler import ErrorHandler
from models import APIError, APIErrorInfo, ValidationError, ValidationErrorInfo


@pytest.fixture
def handler():
    return ErrorHandler()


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

    assert result.title == "Invalid API Key"
    assert result.detail == "API key is invalid or missing"
    assert result.retry_available is False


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

    assert result.title == "Location Not Found"
    assert result.detail == "Location not found"
    assert result.retry_available is False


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

    assert result.title == "Network Error"
    assert result.detail == "Network connection failed"
    assert result.retry_available is True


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
    assert result.detail == "Service responded with an unmapped API error"
    assert result.retry_available is True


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
    assert result.detail == "Input failed validation for an unknown reason"
    assert result.retry_available is False


@pytest.mark.requirement("ER-03")
def test_to_error_message_unexpected_exception_maps_to_unexpected_error(handler):
    error = RuntimeError("disk temporarily unavailable")

    result = handler.to_error_message(error)

    assert result.title == "Unexpected Error"
    assert result.detail == "disk temporarily unavailable"
    assert result.retry_available is False