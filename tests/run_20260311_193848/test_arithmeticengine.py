import math

import pytest

from arithmeticengine import ArithmeticEngine
from models import OperandPairType, CalculationStatus


@pytest.fixture
def engine():
    return ArithmeticEngine()


def _make_operand_pair(*, operand_a, operand_b, operator_symbol):
    return OperandPairType(
        operand_a=operand_a,
        operand_b=operand_b,
        operator_symbol=operator_symbol,
    )


def _assert_ok_result(result, expected_value):
    assert result is not None
    assert isinstance(result.result_value, float)
    assert math.isfinite(result.result_value)
    assert result.result_value == pytest.approx(expected_value)
    assert result.status == CalculationStatus.OK
    assert result.error_code == 0


def _assert_error_result(result, expected_error_code):
    assert result is not None
    assert isinstance(result.result_value, float)
    assert math.isfinite(result.result_value)
    assert result.status == CalculationStatus.ERROR
    assert result.error_code == expected_error_code
    assert result.error_code > 0


@pytest.mark.requirement("FR-02")
def test_compute_addition_returns_ok_with_correct_sum(engine):
    operand_pair = _make_operand_pair(
        operand_a=10.5,
        operand_b=4.25,
        operator_symbol="+",
    )

    result = engine.compute(operand_pair)

    _assert_ok_result(result, 14.75)


@pytest.mark.requirement("FR-02")
def test_compute_addition_supports_negative_operands(engine):
    operand_pair = _make_operand_pair(
        operand_a=-3.5,
        operand_b=-2.5,
        operator_symbol="+",
    )

    result = engine.compute(operand_pair)

    _assert_ok_result(result, -6.0)


@pytest.mark.requirement("FR-02")
def test_compute_addition_rejects_non_finite_operand_in_input_model(engine):
    with pytest.raises(Exception):
        _make_operand_pair(
            operand_a=float("inf"),
            operand_b=1.0,
            operator_symbol="+",
        )


@pytest.mark.requirement("FR-02")
def test_compute_addition_rejects_out_of_range_operand_in_input_model(engine):
    with pytest.raises(Exception):
        _make_operand_pair(
            operand_a=1000000001.0,
            operand_b=1.0,
            operator_symbol="+",
        )


@pytest.mark.requirement("FR-03")
def test_compute_subtraction_returns_ok_with_correct_difference(engine):
    operand_pair = _make_operand_pair(
        operand_a=9.0,
        operand_b=2.5,
        operator_symbol="-",
    )

    result = engine.compute(operand_pair)

    _assert_ok_result(result, 6.5)


@pytest.mark.requirement("FR-03")
def test_compute_subtraction_supports_negative_result(engine):
    operand_pair = _make_operand_pair(
        operand_a=2.0,
        operand_b=5.5,
        operator_symbol="-",
    )

    result = engine.compute(operand_pair)

    _assert_ok_result(result, -3.5)


@pytest.mark.requirement("FR-03")
def test_compute_subtraction_rejects_invalid_operator_length_in_input_model(engine):
    with pytest.raises(Exception):
        _make_operand_pair(
            operand_a=2.0,
            operand_b=1.0,
            operator_symbol="--",
        )


@pytest.mark.requirement("FR-03")
def test_compute_subtraction_rejects_nan_operand_in_input_model(engine):
    with pytest.raises(Exception):
        _make_operand_pair(
            operand_a=float("nan"),
            operand_b=1.0,
            operator_symbol="-",
        )


@pytest.mark.requirement("FR-04")
def test_compute_multiplication_returns_ok_with_correct_product(engine):
    operand_pair = _make_operand_pair(
        operand_a=3.0,
        operand_b=2.5,
        operator_symbol="*",
    )

    result = engine.compute(operand_pair)

    _assert_ok_result(result, 7.5)


@pytest.mark.requirement("FR-04")
def test_compute_multiplication_with_zero_returns_zero_ok(engine):
    operand_pair = _make_operand_pair(
        operand_a=0.0,
        operand_b=999.0,
        operator_symbol="*",
    )

    result = engine.compute(operand_pair)

    _assert_ok_result(result, 0.0)


@pytest.mark.requirement("FR-04")
def test_compute_multiplication_rejects_invalid_operator_symbol_in_input_model(engine):
    with pytest.raises(Exception):
        _make_operand_pair(
            operand_a=3.0,
            operand_b=4.0,
            operator_symbol="x",
        )


@pytest.mark.requirement("FR-04")
def test_compute_multiplication_rejects_operand_below_minimum_range(engine):
    with pytest.raises(Exception):
        _make_operand_pair(
            operand_a=1.0,
            operand_b=-1000000001.0,
            operator_symbol="*",
        )


@pytest.mark.requirement("FR-05")
def test_compute_division_returns_ok_with_correct_quotient(engine):
    operand_pair = _make_operand_pair(
        operand_a=7.5,
        operand_b=2.5,
        operator_symbol="/",
    )

    result = engine.compute(operand_pair)

    _assert_ok_result(result, 3.0)


@pytest.mark.requirement("FR-05")
def test_compute_division_handles_negative_operands(engine):
    operand_pair = _make_operand_pair(
        operand_a=-9.0,
        operand_b=3.0,
        operator_symbol="/",
    )

    result = engine.compute(operand_pair)

    _assert_ok_result(result, -3.0)


@pytest.mark.requirement("FR-05")
def test_compute_division_by_zero_returns_error_with_code_1001(engine):
    operand_pair = _make_operand_pair(
        operand_a=10.0,
        operand_b=0.0,
        operator_symbol="/",
    )

    result = engine.compute(operand_pair)

    _assert_error_result(result, 1001)


@pytest.mark.requirement("FR-05")
def test_compute_division_by_zero_does_not_report_ok(engine):
    operand_pair = _make_operand_pair(
        operand_a=-123.456,
        operand_b=0.0,
        operator_symbol="/",
    )

    result = engine.compute(operand_pair)

    assert result.status == CalculationStatus.ERROR
    assert result.error_code == 1001
    assert result.status != CalculationStatus.OK


@pytest.mark.requirement("ER-01")
def test_compute_returns_invalid_operator_error_code_1002_when_bypassing_model_validation(engine):
    class InvalidOperandPair:
        def __init__(self):
            self.operand_a = 8.0
            self.operand_b = 2.0
            self.operator_symbol = "%"

    result = engine.compute(InvalidOperandPair())

    _assert_error_result(result, 1002)


@pytest.mark.requirement("ER-01")
def test_compute_returns_error_for_unsupported_operator_not_equal_to_ok(engine):
    class InvalidOperandPair:
        def __init__(self):
            self.operand_a = 1.0
            self.operand_b = 1.0
            self.operator_symbol = "^"

    result = engine.compute(InvalidOperandPair())

    assert result.status == CalculationStatus.ERROR
    assert result.error_code == 1002
    assert result.error_code > 0


@pytest.mark.requirement("ER-01")
def test_compute_invalid_input_model_rejects_extra_fields_at_instantiation(engine):
    with pytest.raises(Exception):
        OperandPairType(
            operand_a=1.0,
            operand_b=2.0,
            operator_symbol="+",
            unexpected_field=123,
        )


@pytest.mark.requirement("ER-01")
def test_compute_invalid_operator_model_instantiation_fails_before_execution(engine):
    with pytest.raises(Exception):
        _make_operand_pair(
            operand_a=5.0,
            operand_b=3.0,
            operator_symbol="?",
        )