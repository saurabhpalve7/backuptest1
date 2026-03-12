"""
ASPICE Traceability Header
--------------------------
Software Unit ID: ErrorHandler
Requirement IDs: [ER-01, ER-02, ER-03]
"""

from __future__ import annotations

from models import APIError, ErrorMessage, ValidationError


class ErrorHandler:
    """Maps internal exceptions to user-readable error messages."""

    # REQ_REF: ER-01 | DESC: Display clear error when API key is invalid or missing.
    # REQ_REF: ER-02 | DESC: Display helpful error message when location is not found.
    # REQ_REF: ER-03 | DESC: Handle network errors and display retry options.
    def to_error_message(self, error: Exception) -> ErrorMessage:
        if isinstance(error, ValidationError):
            info = error.info
            title_map = {
                "INVALID_API_KEY_FORMAT": "Invalid API Key",
                "INVALID_CITY_NAME": "Invalid City Name",
                "INVALID_COORDINATES": "Invalid Coordinates",
                "LOCATION_MODE_CONFLICT": "Invalid Location Selection",
            }
            return ErrorMessage(
                title=title_map.get(info.code, "Validation Error"),
                detail=info.message if not info.details else f"{info.message} Details: {info.details}",
                retry_available=False,
            )

        if isinstance(error, APIError):
            info = error.info
            title_map = {
                "INVALID_API_KEY": "Unauthorized API Key",
                "LOCATION_NOT_FOUND": "Location Not Found",
                "NETWORK_ERROR": "Network Error",
                "WEATHER_API_ERROR": "Weather Service Error",
                "MALFORMED_API_PAYLOAD": "Malformed Weather Response",
                "MALFORMED_CURRENT_WEATHER": "Current Weather Parse Error",
                "MALFORMED_FORECAST": "Forecast Parse Error",
                "INVALID_LOCATION_PAYLOAD": "Invalid Location Payload",
                "INVALID_API_KEY_FORMAT": "Invalid API Key",
            }
            return ErrorMessage(
                title=title_map.get(info.code, "API Error"),
                detail=info.message if not info.details else f"{info.message} Details: {info.details}",
                retry_available=info.retry_available,
            )

        return ErrorMessage(
            title="Unexpected Error",
            detail=str(error),
            retry_available=False,
        )
