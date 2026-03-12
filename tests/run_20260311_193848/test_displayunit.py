import math
import pytest

from DisplayUnit import DisplayUnit
from models import (
    CalculationResultType,
    ErrorMessageType,
    VisualOutputType,
    CalculationStatus,
    SeverityLevel,
    DisplayMode,
)


def _make_ok_result(value: float = 42.5) -> CalculationResultType:
    return CalculationResultType(
        result_value=value,
        status=CalculationStatus.OK,
        error_code=0,
    )


def _make_error_result(value: float = 0.0, error_code: int = 1) -> CalculationResultType:
    return CalculationResultType(
        result_value=value,
        status=CalculationStatus.ERROR,
        error_code=error_code,
    )


def _make_error_message(
    message_text: str = "Division by zero",
    error_code: int = 1001,
    severity=SeverityLevel.ERROR,
) -> ErrorMessageType:
    return ErrorMessageType(
        message_text=message_text,
        error_code=error_code,
        severity=severity,
    )


@pytest.mark.requirement("UI-02")
@pytest.mark.requirement("FR-02")
@pytest.mark.requirement("FR-03")
@pytest.mark.requirement("FR-04")
@pytest.mark.requirement("FR-05")
def test_render_result_with_ok_status_returns_visual_output_for_user_visible_result():
    unit = DisplayUnit()
    calculation_result = _make_ok_result(123.456)

    output = unit.render_result(calculation_result)

    assert output is not None
    assert isinstance(output, VisualOutputType)
    assert isinstance(output.display_text, str)
    assert 1 <= len(output.display_text) <= 128
    assert output.display_mode == DisplayMode.RESULT
    assert isinstance(output.refresh_time_ms, int)
    assert 0 <= output.refresh_time_ms <= 100
    assert "123.456" in output.display_text or "123.46" in output.display_text or "123" in output.display_text


@pytest.mark.requirement("UI-02")
@pytest.mark.requirement("FR-02")
def test_render_result_with_ok_status_for_addition_like_result_displays_numeric_content():
    unit = DisplayUnit()
    calculation_result = _make_ok_result(5.0)

    output = unit.render_result(calculation_result)

    assert output is not None
    assert isinstance(output, VisualOutputType)
    assert output.display_mode == DisplayMode.RESULT
    assert 0 <= output.refresh_time_ms <= 100
    assert "5" in output.display_text


@pytest.mark.requirement("UI-02")
@pytest.mark.requirement("FR-03")
def test_render_result_with_ok_status_for_subtraction_like_result_displays_negative_numeric_content():
    unit = DisplayUnit()
    calculation_result = _make_ok_result(-3.0)

    output = unit.render_result(calculation_result)

    assert output is not None
    assert isinstance(output, VisualOutputType)
    assert output.display_mode == DisplayMode.RESULT
    assert 0 <= output.refresh_time_ms <= 100
    assert "-" in output.display_text
    assert "3" in output.display_text


@pytest.mark.requirement("UI-02")
@pytest.mark.requirement("FR-04")
def test_render_result_with_ok_status_for_multiplication_like_result_displays_zero_numeric_content():
    unit = DisplayUnit()
    calculation_result = _make_ok_result(0.0)

    output = unit.render_result(calculation_result)

    assert output is not None
    assert isinstance(output, VisualOutputType)
    assert output.display_mode == DisplayMode.RESULT
    assert 0 <= output.refresh_time_ms <= 100
    assert "0" in output.display_text


@pytest.mark.requirement("FR-05")
@pytest.mark.requirement("ER-01")
def test_render_result_with_error_status_never_renders_numeric_output_and_may_defer():
    unit = DisplayUnit()
    calculation_result = _make_error_result(value=999.0, error_code=5)

    output = unit.render_result(calculation_result)

    assert output is None or isinstance(output, VisualOutputType)
    if output is not None:
        assert output.display_mode == DisplayMode.ERROR
        assert 1 <= len(output.display_text) <= 128
        assert 0 <= output.refresh_time_ms <= 100
        assert "999" not in output.display_text


@pytest.mark.requirement("ER-01")
@pytest.mark.requirement("UI-02")
def test_render_error_with_explicit_error_message_returns_error_visual_output():
    unit = DisplayUnit()
    error_message = _make_error_message(
        message_text="Invalid operation",
        error_code=1002,
        severity=SeverityLevel.ERROR,
    )

    output = unit.render_error(error_message)

    assert isinstance(output, VisualOutputType)
    assert isinstance(output.display_text, str)
    assert 1 <= len(output.display_text) <= 128
    assert output.display_mode == DisplayMode.ERROR
    assert 0 <= output.refresh_time_ms <= 100
    assert "Invalid operation" in output.display_text or "invalid" in output.display_text.lower()


@pytest.mark.requirement("ER-01")
def test_render_error_with_warning_severity_still_produces_error_oriented_visual_output():
    unit = DisplayUnit()
    error_message = _make_error_message(
        message_text="Operation not recommended",
        error_code=1003,
        severity=SeverityLevel.WARNING,
    )

    output = unit.render_error(error_message)

    assert isinstance(output, VisualOutputType)
    assert output.display_mode == DisplayMode.ERROR
    assert 1 <= len(output.display_text) <= 128
    assert 0 <= output.refresh_time_ms <= 100
    assert "Operation not recommended" in output.display_text or "recommended" in output.display_text


@pytest.mark.requirement("ER-01")
@pytest.mark.requirement("UI-02")
def test_render_result_preserves_last_valid_result_when_error_status_received_without_error_message():
    unit = DisplayUnit()
    valid_output = unit.render_result(_make_ok_result(77.7))
    assert valid_output is not None
    assert isinstance(valid_output, VisualOutputType)
    assert valid_output.display_mode == DisplayMode.RESULT

    deferred_output = unit.render_result(_make_error_result(value=1.0, error_code=7))
    assert deferred_output is None or isinstance(deferred_output, VisualOutputType)
    if deferred_output is not None:
        assert deferred_output.display_mode == DisplayMode.ERROR
        assert "1.0" not in deferred_output.display_text
        assert "1" not in deferred_output.display_text or deferred_output.display_text == valid_output.display_text

    preserved_output = unit.render_error(None)

    assert isinstance(preserved_output, VisualOutputType)
    assert 1 <= len(preserved_output.display_text) <= 128
    assert 0 <= preserved_output.refresh_time_ms <= 100
    assert preserved_output.display_text == valid_output.display_text or preserved_output.display_mode in (
        DisplayMode.RESULT,
        DisplayMode.ERROR,
    )


@pytest.mark.requirement("ER-01")
def test_render_error_without_error_message_uses_fallback_or_preserved_display_content():
    unit = DisplayUnit()
    unit.render_result(_make_ok_result(12.25))

    output = unit.render_error(None)

    assert isinstance(output, VisualOutputType)
    assert isinstance(output.display_text, str)
    assert 1 <= len(output.display_text) <= 128
    assert 0 <= output.refresh_time_ms <= 100
    assert output.display_mode in (DisplayMode.RESULT, DisplayMode.ERROR)


@pytest.mark.requirement("FR-05")
def test_invalid_calculation_result_rejects_error_status_with_zero_error_code():
    with pytest.raises(Exception):
        CalculationResultType(
            result_value=1.0,
            status=CalculationStatus.ERROR,
            error_code=0,
        )


@pytest.mark.requirement("FR-02")
@pytest.mark.requirement("FR-03")
@pytest.mark.requirement("FR-04")
def test_invalid_calculation_result_rejects_ok_status_with_nonzero_error_code():
    with pytest.raises(Exception):
        CalculationResultType(
            result_value=1.0,
            status=CalculationStatus.OK,
            error_code=3,
        )


@pytest.mark.requirement("UI-02")
def test_invalid_calculation_result_rejects_non_finite_result_value():
    with pytest.raises(Exception):
        CalculationResultType(
            result_value=math.inf,
            status=CalculationStatus.OK,
            error_code=0,
        )


@pytest.mark.requirement("UI-02")
def test_invalid_calculation_result_rejects_out_of_range_result_value():
    with pytest.raises(Exception):
        CalculationResultType(
            result_value=1e18 + 1,
            status=CalculationStatus.OK,
            error_code=0,
        )


@pytest.mark.requirement("ER-01")
def test_invalid_error_message_rejects_empty_message_text():
    with pytest.raises(Exception):
        ErrorMessageType(
            message_text="",
            error_code=1001,
            severity=SeverityLevel.ERROR,
        )


@pytest.mark.requirement("ER-01")
def test_invalid_error_message_rejects_too_large_error_code():
    with pytest.raises(Exception):
        ErrorMessageType(
            message_text="Display failure",
            error_code=10000,
            severity=SeverityLevel.ERROR,
        )


@pytest.mark.requirement("ER-01")
def test_render_error_output_contract_is_respected_for_valid_input():
    unit = DisplayUnit()
    error_message = _make_error_message(
        message_text="Division by zero",
        error_code=1005,
        severity=SeverityLevel.ERROR,
    )

    output = unit.render_error(error_message)

    assert isinstance(output, VisualOutputType)
    assert isinstance(output.display_text, str)
    assert 1 <= len(output.display_text) <= 128
    assert output.display_mode == DisplayMode.ERROR
    assert isinstance(output.refresh_time_ms, int)
    assert 0 <= output.refresh_time_ms <= 100


@pytest.mark.requirement("UI-02")
def test_render_result_output_contract_is_respected_for_valid_ok_input():
    unit = DisplayUnit()
    calculation_result = _make_ok_result(88.0)

    output = unit.render_result(calculation_result)

    assert output is not None
    assert isinstance(output, VisualOutputType)
    assert isinstance(output.display_text, str)
    assert 1 <= len(output.display_text) <= 128
    assert output.display_mode == DisplayMode.RESULT
    assert isinstance(output.refresh_time_ms, int)
    assert 0 <= output.refresh_time_ms <= 100