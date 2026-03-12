import pytest

from ErrorHandler import ErrorHandler
from models import CalculationResultType, ErrorMessageType, StatusCode, MessageCode


def _make_handler():
    return ErrorHandler()


def _make_error_payload(status_code, error_flag=1, result_value=0.0):
    return CalculationResultType(
        result_value=result_value,
        status_code=status_code,
        error_flag=error_flag,
    )


@pytest.mark.requirement("ER-01")
def test_to_error_message_returns_error_message_for_invalid_operation():
    handler = _make_handler()
    payload = _make_error_payload(
        status_code=StatusCode.INVALID_OPERATION,
        error_flag=1,
        result_value=0.0,
    )

    result = handler.to_error_message(payload)

    assert isinstance(result, ErrorMessageType)
    assert result.message_text == "ERROR"
    assert result.message_code == MessageCode.INVOP


@pytest.mark.requirement("ER-01")
def test_to_error_message_returns_divide_by_zero_mapping():
    handler = _make_handler()
    payload = _make_error_payload(
        status_code=StatusCode.DIVIDE_BY_ZERO,
        error_flag=1,
        result_value=1.0,
    )

    result = handler.to_error_message(payload)

    assert isinstance(result, ErrorMessageType)
    assert isinstance(result.message_text, str)
    assert 1 <= len(result.message_text) <= 64
    assert result.message_code == MessageCode.DIV0


@pytest.mark.requirement("ER-01")
def test_to_error_message_returns_invalid_input_mapping():
    handler = _make_handler()
    payload = _make_error_payload(
        status_code=StatusCode.INVALID_INPUT,
        error_flag=1,
        result_value=-5.0,
    )

    result = handler.to_error_message(payload)

    assert isinstance(result, ErrorMessageType)
    assert isinstance(result.message_text, str)
    assert 1 <= len(result.message_text) <= 64
    assert result.message_code == MessageCode.INVINPUT


@pytest.mark.requirement("ER-01")
def test_to_error_message_ignores_ok_result_for_message_generation():
    handler = _make_handler()
    payload = CalculationResultType(
        result_value=42.0,
        status_code=StatusCode.OK,
        error_flag=0,
    )

    result = handler.to_error_message(payload)

    assert result is None


@pytest.mark.requirement("ER-01")
def test_to_error_message_is_deterministic_for_same_invalid_operation_input():
    handler = _make_handler()
    payload = _make_error_payload(
        status_code=StatusCode.INVALID_OPERATION,
        error_flag=1,
        result_value=123.456,
    )

    result_1 = handler.to_error_message(payload)
    result_2 = handler.to_error_message(payload)

    assert isinstance(result_1, ErrorMessageType)
    assert isinstance(result_2, ErrorMessageType)
    assert result_1.message_text == result_2.message_text
    assert result_1.message_code == result_2.message_code
    assert result_1.message_text == "ERROR"
    assert result_1.message_code == MessageCode.INVOP


@pytest.mark.requirement("ER-01")
def test_to_error_message_rejects_invalid_payload_when_error_flag_not_allowed():
    handler = _make_handler()

    with pytest.raises(Exception):
        payload = CalculationResultType(
            result_value=0.0,
            status_code=StatusCode.INVALID_OPERATION,
            error_flag=2,
        )
        handler.to_error_message(payload)


@pytest.mark.requirement("ER-01")
def test_to_error_message_rejects_inconsistent_ok_status_with_error_flag_one():
    handler = _make_handler()

    with pytest.raises(Exception):
        payload = CalculationResultType(
            result_value=0.0,
            status_code=StatusCode.OK,
            error_flag=1,
        )
        handler.to_error_message(payload)


@pytest.mark.requirement("ER-01")
def test_to_error_message_rejects_inconsistent_error_status_with_error_flag_zero():
    handler = _make_handler()

    with pytest.raises(Exception):
        payload = CalculationResultType(
            result_value=0.0,
            status_code=StatusCode.INVALID_INPUT,
            error_flag=0,
        )
        handler.to_error_message(payload)


@pytest.mark.requirement("ER-01")
def test_to_error_message_rejects_non_finite_result_value():
    handler = _make_handler()

    with pytest.raises(Exception):
        payload = CalculationResultType(
            result_value=float("inf"),
            status_code=StatusCode.INVALID_OPERATION,
            error_flag=1,
        )
        handler.to_error_message(payload)


@pytest.mark.requirement("ER-01")
def test_to_error_message_rejects_out_of_range_result_value():
    handler = _make_handler()

    with pytest.raises(Exception):
        payload = CalculationResultType(
            result_value=1e19,
            status_code=StatusCode.INVALID_OPERATION,
            error_flag=1,
        )
        handler.to_error_message(payload)


@pytest.mark.requirement("ER-01")
def test_to_error_message_output_contract_for_invalid_operation_is_user_presentable():
    handler = _make_handler()
    payload = _make_error_payload(
        status_code=StatusCode.INVALID_OPERATION,
        error_flag=1,
        result_value=0.0,
    )

    result = handler.to_error_message(payload)

    assert isinstance(result, ErrorMessageType)
    assert isinstance(result.message_text, str)
    assert result.message_text == "ERROR"
    assert all(32 <= ord(ch) <= 126 for ch in result.message_text)
    assert result.message_code == MessageCode.INVOP