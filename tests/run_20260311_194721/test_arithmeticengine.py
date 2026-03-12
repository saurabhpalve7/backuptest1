import math

import pytest

from ArithmeticEngine import ArithmeticEngine
from models import OperandPairType, CalculationStatus


def _make_engine():
    return ArithmeticEngine()


def _assert_success_result(result, expected_value):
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
    assert isinstance(result.error_code, int)
    assert result.error_code == expected_error_code
    assert result.error_code > 0


@pytest.mark.requirement("FR-02")
def test_compute_addition_returns_ok_and_sum_for_positive_numbers():
    engine = _make_engine()
    operand_pair = OperandPairType(operand_a=10.5, operand_b=4.5, operator_symbol="+")

    result = engine.compute(operand_pair)

    _assert_success_result(result, 15.0)


@pytest.mark.requirement("FR-02")
def test_compute_addition_returns_ok_and_sum_for_negative_and_positive_numbers():
    engine = _make_engine()
    operand_pair = OperandPairType(operand_a=-3.25, operand_b=8.0, operator_symbol="+")

    result = engine.compute(operand_pair)

    _assert_success_result(result, 4.75)


@pytest.mark.requirement("FR-02")
def test_compute_addition_rejects_non_finite_operand_at_model_creation():
    with pytest.raises(Exception):
        OperandPairType(operand_a=float("inf"), operand_b=1.0, operator_symbol="+")


@pytest.mark.requirement("FR-03")
def test_compute_subtraction_returns_ok_and_difference():
    engine = _make_engine()
    operand_pair = OperandPairType(operand_a=20.0, operand_b=7.5, operator_symbol="-")

    result = engine.compute(operand_pair)

    _assert_success_result(result, 12.5)


@pytest.mark.requirement("FR-03")
def test_compute_subtraction_returns_ok_and_negative_result_when_second_is_larger():
    engine = _make_engine()
    operand_pair = OperandPairType(operand_a=2.0, operand_b=5.5, operator_symbol="-")

    result = engine.compute(operand_pair)

    _assert_success_result(result, -3.5)


@pytest.mark.requirement("FR-03")
def test_compute_subtraction_rejects_out_of_range_operand_at_model_creation():
    with pytest.raises(Exception):
        OperandPairType(operand_a=1000000001.0, operand_b=1.0, operator_symbol="-")


@pytest.mark.requirement("FR-04")
def test_compute_multiplication_returns_ok_and_product():
    engine = _make_engine()
    operand_pair = OperandPairType(operand_a=6.0, operand_b=7.0, operator_symbol="*")

    result = engine.compute(operand_pair)

    _assert_success_result(result, 42.0)


@pytest.mark.requirement("FR-04")
def test_compute_multiplication_returns_zero_when_operand_is_zero():
    engine = _make_engine()
    operand_pair = OperandPairType(operand_a=12345.0, operand_b=0.0, operator_symbol="*")

    result = engine.compute(operand_pair)

    _assert_success_result(result, 0.0)


@pytest.mark.requirement("FR-04")
def test_compute_multiplication_rejects_nan_operand_at_model_creation():
    with pytest.raises(Exception):
        OperandPairType(operand_a=float("nan"), operand_b=2.0, operator_symbol="*")


@pytest.mark.requirement("FR-05")
def test_compute_division_returns_ok_and_quotient():
    engine = _make_engine()
    operand_pair = OperandPairType(operand_a=9.0, operand_b=4.0, operator_symbol="/")

    result = engine.compute(operand_pair)

    _assert_success_result(result, 2.25)


@pytest.mark.requirement("FR-05")
def test_compute_division_returns_ok_for_negative_quotient():
    engine = _make_engine()
    operand_pair = OperandPairType(operand_a=-15.0, operand_b=3.0, operator_symbol="/")

    result = engine.compute(operand_pair)

    _assert_success_result(result, -5.0)


@pytest.mark.requirement("FR-05")
def test_compute_division_by_zero_returns_error_with_deterministic_code_1001():
    engine = _make_engine()
    operand_pair = OperandPairType(operand_a=7.0, operand_b=0.0, operator_symbol="/")

    result = engine.compute(operand_pair)

    _assert_error_result(result, 1001)


@pytest.mark.requirement("FR-05")
def test_compute_division_by_zero_never_returns_ok_or_success_error_code():
    engine = _make_engine()
    operand_pair = OperandPairType(operand_a=-1.0, operand_b=0.0, operator_symbol="/")

    result = engine.compute(operand_pair)

    assert result.status == CalculationStatus.ERROR
    assert result.error_code == 1001
    assert result.error_code != 0


@pytest.mark.requirement("ER-01")
def test_compute_invalid_operator_returns_error_with_deterministic_code_1002_when_bypassing_model_validation():
    engine = _make_engine()
    operand_pair = OperandPairType.model_construct(operand_a=3.0, operand_b=2.0, operator_symbol="%")

    result = engine.compute(operand_pair)

    _assert_error_result(result, 1002)


@pytest.mark.requirement("ER-01")
def test_compute_invalid_operator_with_wrong_length_is_rejected_at_model_creation():
    with pytest.raises(Exception):
        OperandPairType(operand_a=3.0, operand_b=2.0, operator_symbol="++")


@pytest.mark.requirement("ER-01")
def test_compute_invalid_operator_empty_string_is_rejected_at_model_creation():
    with pytest.raises(Exception):
        OperandPairType(operand_a=3.0, operand_b=2.0, operator_symbol="")


@pytest.mark.requirement("ER-01")
def test_compute_error_result_respects_contract_for_invalid_operator():
    engine = _make_engine()
    operand_pair = OperandPairType.model_construct(operand_a=11.0, operand_b=5.0, operator_symbol="x")

    result = engine.compute(operand_pair)

    assert result.status == CalculationStatus.ERROR
    assert result.error_code == 1002
    assert isinstance(result.result_value, float)
    assert math.isfinite(result.result_value)