"""
ASPICE Traceability Header
--------------------------
Software Unit ID: SharedModels
Requirement IDs: [FR-01, FR-02, FR-03, FR-04, FR-05, FR-06, FR-07, FR-08, UI-03, ER-01, ER-02, ER-03]
"""

from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class LocationMode(str, Enum):
    """Supported location selection modes."""

    CITY = "city"
    COORDINATES = "coordinates"


class ValidationErrorInfo(BaseModel):
    """Structured validation error payload."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    details: Optional[str] = None


class APIErrorInfo(BaseModel):
    """Structured API/runtime error payload."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    details: Optional[str] = None
    retry_available: bool = False


class ValidationError(Exception):
    """Raiseable validation exception carrying structured payload."""

    def __init__(self, info: ValidationErrorInfo) -> None:
        self.info = info
        super().__init__(info.message)


class APIError(Exception):
    """Raiseable API exception carrying structured payload."""

    def __init__(self, info: APIErrorInfo) -> None:
        self.info = info
        super().__init__(info.message)


class APIKeyInputData(BaseModel):
    """Raw API key input prior to validation."""

    model_config = ConfigDict(extra="forbid")

    api_key: str = Field(..., min_length=1)


class APIKeyData(BaseModel):
    """Validated API key data."""

    model_config = ConfigDict(extra="forbid")

    api_key: str = Field(..., min_length=64, max_length=64)


class Coordinates(BaseModel):
    """Validated GPS coordinates."""

    model_config = ConfigDict(extra="forbid")

    latitude: float
    longitude: float

    @field_validator("latitude")
    @classmethod
    def validate_latitude(cls, value: float) -> float:
        if not -90.0 <= value <= 90.0:
            raise ValueError("latitude must be within -90.0..90.0")
        return value

    @field_validator("longitude")
    @classmethod
    def validate_longitude(cls, value: float) -> float:
        if not -180.0 <= value <= 180.0:
            raise ValueError("longitude must be within -180.0..180.0")
        return value


class LocationData(BaseModel):
    """Validated location package."""

    model_config = ConfigDict(extra="forbid")

    mode: LocationMode
    city_name: Optional[str] = None
    coordinates: Optional[Coordinates] = None

    @model_validator(mode="after")
    def validate_location_consistency(self) -> "LocationData":
        city_active = self.city_name is not None and self.city_name != ""
        coord_active = self.coordinates is not None
        if self.mode == LocationMode.CITY and city_active and not coord_active:
            return self
        if self.mode == LocationMode.COORDINATES and coord_active and not city_active:
            return self
        raise ValueError("Exactly one location source must be active for the selected mode")


class CurrentWeatherData(BaseModel):
    """Current weather payload."""

    model_config = ConfigDict(extra="forbid")

    temperature_c: float
    humidity_percent: int = Field(..., ge=0, le=100)
    wind_speed_mps: float = Field(..., ge=0.0)
    condition_text: str = Field(..., min_length=1, max_length=200)
    location_label: str = Field(..., min_length=1, max_length=120)


class ForecastEntry(BaseModel):
    """Single forecast entry."""

    model_config = ConfigDict(extra="forbid")

    date_label: str = Field(..., min_length=1, max_length=40)
    temperature_c: float
    humidity_percent: int = Field(..., ge=0, le=100)
    wind_speed_mps: float = Field(..., ge=0.0)
    condition_text: str = Field(..., min_length=1, max_length=200)


class ForecastData(BaseModel):
    """Five-day forecast payload."""

    model_config = ConfigDict(extra="forbid")

    entries: List[ForecastEntry] = Field(..., min_length=5, max_length=5)


class FormattedForecastEntry(BaseModel):
    """Formatted forecast display entry."""

    model_config = ConfigDict(extra="forbid")

    title: str
    subtitle: str


class FormattedWeatherDisplay(BaseModel):
    """Formatted weather information ready for rendering."""

    model_config = ConfigDict(extra="forbid")

    title: str
    current_summary: str
    metrics: List[str] = Field(default_factory=list, max_length=10)
    forecast_items: List[FormattedForecastEntry] = Field(default_factory=list, min_length=5, max_length=5)


class ErrorMessage(BaseModel):
    """User-presentable error message."""

    model_config = ConfigDict(extra="forbid")

    title: str
    detail: str
    retry_available: bool = False
