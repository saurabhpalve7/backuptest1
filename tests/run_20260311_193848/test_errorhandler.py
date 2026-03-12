import pytest

from ErrorHandler import ErrorHandler
from models import CalculationResultType, CalculationStatus, ErrorMessageType, SeverityLevel


@pytest.fixture
def handler():
    return ErrorHandler()


@pytest.mark.requirement("ER-01")
def test_build_error_message_returns_error_message_for_known_error(handler):
    calc_result = CalculationResultType(
        result_value=0.0,
        status=CalculationStatus.ERROR,
        error_code=1001,
    )

    result = handler.build_error_message(calc_result)

    assert result is None or isinstance(result, ErrorMessageType)
    if result is not None:
        assert isinstance(result.message_text, str)
        assert 1 <= len(result.message_text) <= 128
        assert isinstance(result.error_code, int)
        assert 1000 <= result.error_code <= 9999
        assert result.severity in (SeverityLevel.ERROR, SeverityLevel.WARNING)


@pytest.mark.requirement("ER-01")
def test_build_error_message_maps_unknown_error_code_to_generic_invalid_operation(handler):
    calc_result = CalculationResultType(
        result_value=0.0,
        status=CalculationStatus.ERROR,
        error_code=1999,
    )

    result = handler.build_error_message(calc_result)

    assert result is not None
    assert isinstance(result, ErrorMessageType)
    assert result.message_text == "Invalid operation"
    assert result.error_code == 1999
    assert result.severity == SeverityLevel.ERROR


@pytest.mark.requirement("ER-01")
def test_build_error_message_ignores_ok_status_and_returns_none(handler):
    calc_result = CalculationResultType(
        result_value=42.0,
        status=CalculationStatus.OK,
        error_code=0,
    )

    result = handler.build_error_message(calc_result)

    assert result is None


@pytest.mark.requirement("ER-01")
def test_build_error_message_rejects_invalid_ok_status_with_nonzero_error_code(handler):
    with pytest.raises(Exception):
        CalculationResultType(
            result_value=1.0,
            status=CalculationStatus.OK,
            error_code=1001,
        )


@pytest.mark.requirement("ER-01")
def test_build_error_message_rejects_invalid_error_status_with_zero_error_code(handler):
    with pytest.raises(Exception):
        CalculationResultType(
            result_value=1.0,
            status=CalculationStatus.ERROR,
            error_code=0,
        )


@pytest.mark.requirement("FR-05")
def test_build_error_message_handles_division_by_zero_error(handler):
    calc_result = CalculationResultType(
        result_value=0.0,
        status=CalculationStatus.ERROR,
        error_code=1001,
    )

    result = handler.build_error_message(calc_result)

    assert result is not None
    assert isinstance(result, ErrorMessageType)
    assert isinstance(result.message_text, str)
    assert 1 <= len(result.message_text) <= 128
    assert result.error_code >= 1000
    assert result.error_code <= 9999
    assert result.severity in (SeverityLevel.ERROR, SeverityLevel.WARNING)


@pytest.mark.requirement("FR-05")
def test_build_error_message_does_not_emit_error_message_for_successful_division(handler):
    calc_result = CalculationResultType(
        result_value=5.0,
        status=CalculationStatus.OK,
        error_code=0,
    )

    result = handler.build_error_message(calc_result)

    assert result is None


@pytest.mark.requirement("FR-05")
def test_calculation_result_rejects_error_code_below_allowed_range():
    with pytest.raises(Exception):
        CalculationResultType(
            result_value=0.0,
            status=CalculationStatus.ERROR,
            error_code=-1,
        )


@pytest.mark.requirement("FR-05")
def test_calculation_result_rejects_error_code_above_allowed_range():
    with pytest.raises(Exception):
        CalculationResultType(
            result_value=0.0,
            status=CalculationStatus.ERROR,
            error_code=10000,
        )


@pytest.mark.requirement("FR-05")
def test_calculation_result_rejects_non_finite_result_value(handler):
    with pytest.raises(Exception):
        CalculationResultType(
            result_value=float("inf"),
            status=CalculationStatus.OK,
            error_code=0,
        )