import pytest
from pydantic import ValidationError

from errorhandler import ErrorHandler
from models import CalculationResultType, CalculationStatus, ErrorMessageType, SeverityLevel


@pytest.mark.requirement("ER-01")
def test_build_error_message_returns_none_for_successful_result():
    handler = ErrorHandler()
    calculation_result = CalculationResultType(
        result_value=42.0,
        status=CalculationStatus.OK,
        error_code=0,
    )

    result = handler.build_error_message(calculation_result)

    assert result is None


@pytest.mark.requirement("ER-01")
def test_build_error_message_maps_known_error_code_to_error_message():
    handler = ErrorHandler()
    calculation_result = CalculationResultType(
        result_value=0.0,
        status=CalculationStatus.ERROR,
        error_code=1001,
    )

    result = handler.build_error_message(calculation_result)

    assert result is not None
    assert isinstance(result, ErrorMessageType)
    assert result.error_code == 1001
    assert result.severity == SeverityLevel.ERROR
    assert len(result.message_text) >= 1
    assert len(result.message_text) <= 128


@pytest.mark.requirement("ER-01")
def test_build_error_message_falls_back_for_unknown_error_code():
    handler = ErrorHandler()
    calculation_result = CalculationResultType(
        result_value=0.0,
        status=CalculationStatus.ERROR,
        error_code=5555,
    )

    result = handler.build_error_message(calculation_result)

    assert result is not None
    assert isinstance(result, ErrorMessageType)
    assert result.message_text == "Invalid operation"
    assert result.error_code == 1999
    assert result.severity == SeverityLevel.ERROR


@pytest.mark.requirement("FR-05")
def test_build_error_message_handles_division_by_zero_error_result():
    handler = ErrorHandler()
    calculation_result = CalculationResultType(
        result_value=0.0,
        status=CalculationStatus.ERROR,
        error_code=1001,
    )

    result = handler.build_error_message(calculation_result)

    assert result is not None
    assert isinstance(result, ErrorMessageType)
    assert result.severity == SeverityLevel.ERROR
    assert result.error_code >= 1000
    assert result.error_code <= 9999
    assert len(result.message_text) >= 1
    assert len(result.message_text) <= 128


@pytest.mark.requirement("FR-05")
def test_build_error_message_rejects_result_value_below_minimum_boundary():
    with pytest.raises(ValidationError):
        CalculationResultType(
            result_value=-1_000_000_000_000_000_000.1,
            status=CalculationStatus.ERROR,
            error_code=1001,
        )