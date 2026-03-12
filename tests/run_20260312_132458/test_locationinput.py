import pytest

from locationinput import LocationInput
from models import Coordinates, LocationData, LocationMode, ValidationError


@pytest.fixture
def component():
    return LocationInput()


@pytest.mark.requirement("FR-02")
@pytest.mark.requirement("FR-07")
@pytest.mark.requirement("UI-02")
def test_build_location_accepts_valid_city_mode_with_trimmed_city_name(component):
    result = component.build_location(mode="  city  ", city_name="  Paris  ")

    assert isinstance(result, LocationData)
    assert result.mode == LocationMode.CITY
    assert result.city_name == "Paris"
    assert result.coordinates is None


@pytest.mark.requirement("FR-02")
@pytest.mark.requirement("FR-07")
def test_build_location_accepts_valid_coordinates_mode(component):
    result = component.build_location(mode="coordinates", latitude=48.8566, longitude=2.3522)

    assert isinstance(result, LocationData)
    assert result.mode == LocationMode.COORDINATES
    assert result.city_name is None
    assert isinstance(result.coordinates, Coordinates)
    assert result.coordinates.latitude == pytest.approx(48.8566)
    assert result.coordinates.longitude == pytest.approx(2.3522)


@pytest.mark.requirement("FR-07")
def test_build_location_rejects_unsupported_mode(component):
    with pytest.raises(ValidationError) as exc_info:
        component.build_location(mode="postal", city_name="Paris")

    assert exc_info.value.info.code == "LOCATION_MODE_CONFLICT"


@pytest.mark.requirement("FR-07")
@pytest.mark.parametrize(
    "city_name",
    [
        None,
        "",
        "   ",
        "Paris123",
        "A" * 101,
    ],
)
def test_build_location_rejects_invalid_city_names(component, city_name):
    with pytest.raises(ValidationError) as exc_info:
        component.build_location(mode="city", city_name=city_name)

    assert exc_info.value.info.code == "INVALID_CITY_NAME"


@pytest.mark.requirement("FR-07")
@pytest.mark.parametrize(
    "latitude, longitude",
    [
        (None, 10.0),
        (10.0, None),
        (91.0, 10.0),
        (-91.0, 10.0),
        (10.0, 181.0),
        (10.0, -181.0),
        ("north", 10.0),
        (10.0, "east"),
    ],
)
def test_build_location_rejects_invalid_coordinates(component, latitude, longitude):
    with pytest.raises(ValidationError) as exc_info:
        component.build_location(mode="coordinates", latitude=latitude, longitude=longitude)

    assert exc_info.value.info.code == "INVALID_COORDINATES"


@pytest.mark.requirement("FR-07")
def test_build_location_rejects_both_city_and_coordinates_active_in_city_mode(component):
    with pytest.raises(ValidationError) as exc_info:
        component.build_location(
            mode="city",
            city_name="Paris",
            latitude=48.8566,
            longitude=2.3522,
        )

    assert exc_info.value.info.code in {"INVALID_CITY_NAME", "LOCATION_MODE_CONFLICT", "INVALID_COORDINATES"}


@pytest.mark.requirement("FR-07")
def test_build_location_rejects_missing_location_source_in_coordinates_mode(component):
    with pytest.raises(ValidationError) as exc_info:
        component.build_location(mode="coordinates")

    assert exc_info.value.info.code == "INVALID_COORDINATES"


@pytest.mark.requirement("FR-02")
def test_build_location_accepts_boundary_coordinate_values(component):
    result = component.build_location(mode="coordinates", latitude=-90.0, longitude=180.0)

    assert result.mode == LocationMode.COORDINATES
    assert result.city_name is None
    assert result.coordinates is not None
    assert result.coordinates.latitude == pytest.approx(-90.0)
    assert result.coordinates.longitude == pytest.approx(180.0)