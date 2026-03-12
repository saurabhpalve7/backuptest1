import math

import pytest

from ArithmeticEngine import ArithmeticEngine
from models import OperandPairType, OperationCode, StatusCode


@pytest.fixture
def engine():
    return ArithmeticEngine()


def _status_value(status):
    return getattr(status, "value", status)


@pytest.mark.requirement("FR-02")
def test_calculate_addition_happy_path_returns_ok_result(engine):
    payload = OperandPairType(
        operand_a=10.5,
        operand_b=4.5,
        operator_code=OperationCode.ADD,
    )

    result = engine.calculate(payload)

    assert result is not None
    assert isinstance(result.result_value, float)
    assert math.isclose(result.result_value, 15.0, rel_tol=0.0, abs_tol=1e-9)
    assert _status_value(result.status_code) == _status_value(StatusCode.OK)
    assert result.error_flag == 0


@pytest.mark.requirement("FR-02")
def test_calculate_addition_with_negative_operand_returns_ok_result(engine):
    payload = OperandPairType(
        operand_a=-3.0,
        operand_b=7.0,
        operator_code=OperationCode.ADD,
    )

    result = engine.calculate(payload)

    assert result is not None
    assert isinstance(result.result_value, float)
    assert math.isclose(result.result_value, 4.0, rel_tol=0.0, abs_tol=1e-9)
    assert _status_value(result.status_code) == _status_value(StatusCode.OK)
    assert result.error_flag == 0


@pytest.mark.requirement("FR-02")
def test_calculate_addition_rejects_non_finite_operand_during_payload_validation():
    with pytest.raises(Exception):
        OperandPairType(
            operand_a=float("inf"),
            operand_b=1.0,
            operator_code=OperationCode.ADD,
        )


@pytest.mark.requirement("FR-02")
def test_calculate_addition_rejects_out_of_range_operand_during_payload_validation():
    with pytest.raises(Exception):
        OperandPairType(
            operand_a=1000000000.1,
            operand_b=1.0,
            operator_code=OperationCode.ADD,
        )


@pytest.mark.requirement("FR-03")
def test_calculate_subtraction_happy_path_returns_ok_result(engine):
    payload = OperandPairType(
        operand_a=10.0,
        operand_b=3.5,
        operator_code=OperationCode.SUBTRACT,
    )

    result = engine.calculate(payload)

    assert result is not None
    assert isinstance(result.result_value, float)
    assert math.isclose(result.result_value, 6.5, rel_tol=0.0, abs_tol=1e-9)
    assert _status_value(result.status_code) == _status_value(StatusCode.OK)
    assert result.error_flag == 0


@pytest.mark.requirement("FR-03")
def test_calculate_subtraction_with_negative_result_returns_ok_result(engine):
    payload = OperandPairType(
        operand_a=2.0,
        operand_b=5.0,
        operator_code=OperationCode.SUBTRACT,
    )

    result = engine.calculate(payload)

    assert result is not None
    assert isinstance(result.result_value, float)
    assert math.isclose(result.result_value, -3.0, rel_tol=0.0, abs_tol=1e-9)
    assert _status_value(result.status_code) == _status_value(StatusCode.OK)
    assert result.error_flag == 0


@pytest.mark.requirement("FR-03")
def test_calculate_subtraction_rejects_nan_operand_during_payload_validation():
    with pytest.raises(Exception):
        OperandPairType(
            operand_a=float("nan"),
            operand_b=2.0,
            operator_code=OperationCode.SUBTRACT,
        )


@pytest.mark.requirement("FR-03")
def test_calculate_subtraction_rejects_invalid_operator_during_payload_validation():
    with pytest.raises(Exception):
        OperandPairType(
            operand_a=5.0,
            operand_b=2.0,
            operator_code="x",
        )


@pytest.mark.requirement("FR-04")
def test_calculate_multiplication_happy_path_returns_ok_result(engine):
    payload = OperandPairType(
        operand_a=6.0,
        operand_b=7.0,
        operator_code=OperationCode.MULTIPLY,
    )

    result = engine.calculate(payload)

    assert result is not None
    assert isinstance(result.result_value, float)
    assert math.isclose(result.result_value, 42.0, rel_tol=0.0, abs_tol=1e-9)
    assert _status_value(result.status_code) == _status_value(StatusCode.OK)
    assert result.error_flag == 0


@pytest.mark.requirement("FR-04")
def test_calculate_multiplication_by_zero_returns_ok_result(engine):
    payload = OperandPairType(
        operand_a=123.456,
        operand_b=0.0,
        operator_code=OperationCode.MULTIPLY,
    )

    result = engine.calculate(payload)

    assert result is not None
    assert isinstance(result.result_value, float)
    assert math.isclose(result.result_value, 0.0, rel_tol=0.0, abs_tol=1e-9)
    assert _status_value(result.status_code) == _status_value(StatusCode.OK)
    assert result.error_flag == 0


@pytest.mark.requirement("FR-04")
def test_calculate_multiplication_rejects_operand_below_min_range_during_payload_validation():
    with pytest.raises(Exception):
        OperandPairType(
            operand_a=1.0,
            operand_b=-1000000000.1,
            operator_code=OperationCode.MULTIPLY,
        )


@pytest.mark.requirement("FR-04")
def test_calculate_multiplication_rejects_extra_field_during_payload_validation():
    with pytest.raises(Exception):
        OperandPairType(
            operand_a=2.0,
            operand_b=3.0,
            operator_code=OperationCode.MULTIPLY,
            unexpected_field=99,
        )


@pytest.mark.requirement("FR-05")
def test_calculate_division_happy_path_returns_ok_result(engine):
    payload = OperandPairType(
        operand_a=9.0,
        operand_b=2.0,
        operator_code=OperationCode.DIVIDE,
    )

    result = engine.calculate(payload)

    assert result is not None
    assert isinstance(result.result_value, float)
    assert math.isclose(result.result_value, 4.5, rel_tol=0.0, abs_tol=1e-9)
    assert _status_value(result.status_code) == _status_value(StatusCode.OK)
    assert result.error_flag == 0


@pytest.mark.requirement("FR-05")
def test_calculate_division_by_zero_returns_divide_by_zero_status(engine):
    payload = OperandPairType(
        operand_a=9.0,
        operand_b=0.0,
        operator_code=OperationCode.DIVIDE,
    )

    result = engine.calculate(payload)

    assert result is not None
    assert isinstance(result.result_value, float)
    assert math.isclose(result.result_value, 0.0, rel_tol=0.0, abs_tol=1e-9)
    assert _status_value(result.status_code) == _status_value(StatusCode.DIVIDE_BY_ZERO)
    assert result.error_flag == 1


@pytest.mark.requirement("FR-05")
def test_calculate_division_by_negative_value_returns_ok_result(engine):
    payload = OperandPairType(
        operand_a=9.0,
        operand_b=-3.0,
        operator_code=OperationCode.DIVIDE,
    )

    result = engine.calculate(payload)

    assert result is not None
    assert isinstance(result.result_value, float)
    assert math.isclose(result.result_value, -3.0, rel_tol=0.0, abs_tol=1e-9)
    assert _status_value(result.status_code) == _status_value(StatusCode.OK)
    assert result.error_flag == 0


@pytest.mark.requirement("FR-05")
def test_calculate_division_rejects_malformed_payload_type(engine):
    with pytest.raises(Exception):
        engine.calculate(
            {
                "operand_a": 8.0,
                "operand_b": 2.0,
                "operator_code": "/",
            }
        )