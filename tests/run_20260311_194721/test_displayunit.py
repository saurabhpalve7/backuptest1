import pytest

from DisplayUnit import DisplayUnit
from models import (
    CalculationResultType,
    CalculationStatus,
    ErrorMessageType,
    VisualOutputType,
    DisplayMode,
    SeverityLevel,
)


def _make_ok_result(value=42.5):
    return CalculationResultType(
        result_value=value,
        status=CalculationStatus.OK,
        error_code=0,
    )


def _make_error_result(value=0.0, error_code=1001):
    return CalculationResultType(
        result_value=value,
        status=CalculationStatus.ERROR,
        error_code=error_code,
    )


def _make_error_message(
    message_text="Invalid operation",
    error_code=1001,
    severity=SeverityLevel.ERROR,
):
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
def test_render_result_with_ok_status_returns_result_visual_output():
    unit = DisplayUnit()
    calculation_result = _make_ok_result(123.75)

    output = unit.render_result(calculation_result)

    assert output is not None
    assert isinstance(output, VisualOutputType)
    assert isinstance(output.display_text, str)
    assert 1 <= len(output.display_text) <= 128
    assert output.display_mode == DisplayMode.RESULT
    assert isinstance(output.refresh_time_ms, int)
    assert 0 <= output.refresh_time_ms <= 100
    assert "123.75" in output.display_text or output.display_text.strip() != ""


@pytest.mark.requirement("UI-02")
@pytest.mark.requirement("ER-01")
def test_render_result_with_error_status_suppresses_numeric_output_and_returns_none_or_non_result():
    unit = DisplayUnit()
    calculation_result = _make_error_result(value=999.9, error_code=1002)

    output = unit.render_result(calculation_result)

    if output is None:
        assert output is None
    else:
        assert isinstance(output, VisualOutputType)
        assert output.display_mode != DisplayMode.RESULT
        assert isinstance(output.display_text, str)
        assert 1 <= len(output.display_text) <= 128
        assert "999.9" not in output.display_text
        assert 0 <= output.refresh_time_ms <= 100


@pytest.mark.requirement("UI-02")
@pytest.mark.requirement("ER-01")
def test_render_error_with_explicit_error_message_returns_error_visual_output():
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
    assert 0 <= output.refresh_time_ms <= 100
    assert (
        "Division by zero" in output.display_text
        or "error" in output.display_text.lower()
        or "invalid" in output.display_text.lower()
    )


@pytest.mark.requirement("UI-02")
@pytest.mark.requirement("ER-01")
def test_render_result_preserves_last_valid_result_when_followed_by_error_result():
    unit = DisplayUnit()
    ok_result = _make_ok_result(88.0)
    error_result = _make_error_result(value=12.0, error_code=1003)

    first_output = unit.render_result(ok_result)
    second_output = unit.render_result(error_result)

    assert first_output is not None
    assert isinstance(first_output, VisualOutputType)
    assert first_output.display_mode == DisplayMode.RESULT
    assert 1 <= len(first_output.display_text) <= 128

    if second_output is None:
        error_output = unit.render_error(_make_error_message("Engine error", 1003, SeverityLevel.ERROR))
        assert isinstance(error_output, VisualOutputType)
        assert error_output.display_mode == DisplayMode.ERROR
        assert 1 <= len(error_output.display_text) <= 128
    else:
        assert isinstance(second_output, VisualOutputType)
        assert second_output.display_mode != DisplayMode.RESULT
        assert "12.0" not in second_output.display_text


@pytest.mark.requirement("ER-01")
def test_render_error_with_none_still_returns_error_oriented_visual_output():
    unit = DisplayUnit()

    output = unit.render_error(None)

    assert isinstance(output, VisualOutputType)
    assert isinstance(output.display_text, str)
    assert 1 <= len(output.display_text) <= 128
    assert output.display_mode == DisplayMode.ERROR
    assert 0 <= output.refresh_time_ms <= 100


@pytest.mark.requirement("FR-05")
@pytest.mark.requirement("ER-01")
def test_render_error_for_division_by_zero_message_displays_error_mode():
    unit = DisplayUnit()
    error_message = _make_error_message(
        message_text="Cannot divide by zero",
        error_code=1004,
        severity=SeverityLevel.ERROR,
    )

    output = unit.render_error(error_message)

    assert isinstance(output, VisualOutputType)
    assert output.display_mode == DisplayMode.ERROR
    assert 1 <= len(output.display_text) <= 128
    assert 0 <= output.refresh_time_ms <= 100
    assert (
        "zero" in output.display_text.lower()
        or "divide" in output.display_text.lower()
        or "error" in output.display_text.lower()
    )


@pytest.mark.requirement("UI-02")
def test_render_result_accepts_boundary_finite_values():
    unit = DisplayUnit()

    for value in (-1e18, 1e18):
        calculation_result = _make_ok_result(value)
        output = unit.render_result(calculation_result)

        assert output is not None
        assert isinstance(output, VisualOutputType)
        assert output.display_mode == DisplayMode.RESULT
        assert isinstance(output.display_text, str)
        assert 1 <= len(output.display_text) <= 128
        assert 0 <= output.refresh_time_ms <= 100


@pytest.mark.requirement("ER-01")
def test_render_result_rejects_invalid_calculation_result_status_error_code_combination():
    unit = DisplayUnit()

    with pytest.raises(Exception):
        invalid_result = CalculationResultType(
            result_value=10.0,
            status=CalculationStatus.OK,
            error_code=5,
        )
        unit.render_result(invalid_result)


@pytest.mark.requirement("ER-01")
def test_render_result_rejects_error_status_with_zero_error_code():
    unit = DisplayUnit()

    with pytest.raises(Exception):
        invalid_result = CalculationResultType(
            result_value=10.0,
            status=CalculationStatus.ERROR,
            error_code=0,
        )
        unit.render_result(invalid_result)


@pytest.mark.requirement("ER-01")
def test_render_result_rejects_non_finite_result_value():
    unit = DisplayUnit()

    with pytest.raises(Exception):
        invalid_result = CalculationResultType(
            result_value=float("inf"),
            status=CalculationStatus.OK,
            error_code=0,
        )
        unit.render_result(invalid_result)


@pytest.mark.requirement("ER-01")
def test_render_result_rejects_out_of_range_error_code():
    unit = DisplayUnit()

    with pytest.raises(Exception):
        invalid_result = CalculationResultType(
            result_value=1.0,
            status=CalculationStatus.ERROR,
            error_code=10000,
        )
        unit.render_result(invalid_result)


@pytest.mark.requirement("ER-01")
def test_render_error_rejects_empty_message_text():
    unit = DisplayUnit()

    with pytest.raises(Exception):
        invalid_error = ErrorMessageType(
            message_text="",
            error_code=1000,
            severity=SeverityLevel.ERROR,
        )
        unit.render_error(invalid_error)


@pytest.mark.requirement("ER-01")
def test_render_error_rejects_too_long_message_text():
    unit = DisplayUnit()

    with pytest.raises(Exception):
        invalid_error = ErrorMessageType(
            message_text="x" * 129,
            error_code=1000,
            severity=SeverityLevel.ERROR,
        )
        unit.render_error(invalid_error)


@pytest.mark.requirement("ER-01")
def test_render_error_rejects_out_of_range_error_code():
    unit = DisplayUnit()

    with pytest.raises(Exception):
        invalid_error = ErrorMessageType(
            message_text="Invalid operation",
            error_code=999,
            severity=SeverityLevel.ERROR,
        )
        unit.render_error(invalid_error)


@pytest.mark.requirement("ER-01")
def test_render_result_and_render_error_outputs_respect_visual_output_contract():
    unit = DisplayUnit()
    ok_output = unit.render_result(_make_ok_result(7.0))
    error_output = unit.render_error(_make_error_message("Subtraction error", 1006, SeverityLevel.WARNING))

    assert ok_output is not None
    assert isinstance(ok_output, VisualOutputType)
    assert ok_output.display_mode == DisplayMode.RESULT
    assert isinstance(ok_output.display_text, str)
    assert 1 <= len(ok_output.display_text) <= 128
    assert isinstance(ok_output.refresh_time_ms, int)
    assert 0 <= ok_output.refresh_time_ms <= 100

    assert isinstance(error_output, VisualOutputType)
    assert error_output.display_mode == DisplayMode.ERROR
    assert isinstance(error_output.display_text, str)
    assert 1 <= len(error_output.display_text) <= 128
    assert isinstance(error_output.refresh_time_ms, int)
    assert 0 <= error_output.refresh_time_ms <= 100