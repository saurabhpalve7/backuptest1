"""
ASPICE Traceability Header
--------------------------
Software Unit ID: LocationInput
Requirement IDs: [FR-02, FR-07, UI-02]
"""

from __future__ import annotations

import re
import time
from typing import Optional

from models import Coordinates, LocationData, LocationMode, ValidationError, ValidationErrorInfo


class LocationInput:
    """Validates city or coordinate input and produces LocationData."""

    CITY_PATTERN = re.compile(r"^[A-Za-zÀ-ÿ .'-]{1,100}$")

    # REQ_REF: FR-02 | DESC: Accept location input as city name or GPS coordinates.
    # REQ_REF: FR-07 | DESC: Validate location data before API calls.
    # REQ_REF: UI-02 | DESC: Support UI mode-specific location input fields.
    def build_location(
        self,
        mode: str,
        city_name: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
    ) -> LocationData:
        start_time = time.perf_counter()

        normalized_mode = mode.strip().lower()
        if normalized_mode not in {LocationMode.CITY.value, LocationMode.COORDINATES.value}:
            raise ValidationError(
                ValidationErrorInfo(
                    code="LOCATION_MODE_CONFLICT",
                    message="Location mode must be either city or coordinates.",
                    details=f"Received unsupported mode '{mode}'.",
                )
            )

        if normalized_mode == LocationMode.CITY.value:
            normalized_city = (city_name or "").strip()
            if not normalized_city or not self.CITY_PATTERN.fullmatch(normalized_city):
                raise ValidationError(
                    ValidationErrorInfo(
                        code="INVALID_CITY_NAME",
                        message="City name must be 1 to 100 valid characters.",
                        details="Use letters, spaces, hyphen, apostrophe, or period only.",
                    )
                )
            result = LocationData(mode=LocationMode.CITY, city_name=normalized_city, coordinates=None)
        else:
            if latitude is None or longitude is None:
                raise ValidationError(
                    ValidationErrorInfo(
                        code="INVALID_COORDINATES",
                        message="Latitude and longitude are both required.",
                        details="Coordinate mode requires numeric latitude and longitude inputs.",
                    )
                )
            try:
                coordinates = Coordinates(latitude=float(latitude), longitude=float(longitude))
            except (TypeError, ValueError) as exc:
                raise ValidationError(
                    ValidationErrorInfo(
                        code="INVALID_COORDINATES",
                        message="Coordinates must be numeric and within valid ranges.",
                        details=str(exc),
                    )
                ) from exc
            result = LocationData(mode=LocationMode.COORDINATES, city_name=None, coordinates=coordinates)

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        if elapsed_ms >= 15.0:
            raise ValidationError(
                ValidationErrorInfo(
                    code="LOCATION_VALIDATION_TIMEOUT",
                    message="Location validation exceeded time budget.",
                    details=f"Measured {elapsed_ms:.3f} ms.",
                )
            )
        return result
