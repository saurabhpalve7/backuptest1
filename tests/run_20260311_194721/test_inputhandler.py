import pytest

from InputHandler import InputHandler
from models import NumericKeyPressType, OperatorKeyPressType


def _make_handler() -> InputHandler:
    return InputHandler()


def _make_numeric_keypress(key_label: str, press_duration_ms: int) -> NumericKeyPressType:
    return NumericKeyPressType(
        key_label=key_label,
        key_code=ord(key_label),
        press_duration_ms=press_duration_ms,
    )


def _make_operator_keypress(operator_symbol: str, press_duration_ms: int) -> OperatorKeyPressType:
    return OperatorKeyPressType(
        operator_symbol=operator_symbol,
        key_code=ord(operator_symbol),
        press_duration_ms=press_duration_ms,
    )


@pytest.mark.requirement("FR-01")
def test_process_numeric_keypress_appends_digit_to_operand_a_when_no_operator_selected():
    handler = _make_handler()

    digit = _make_numeric_keypress(key_label="7", press_duration_ms=100)

    buffer_value = handler.process_numeric_keypress(
        key_label=digit.key_label,
        press_duration_ms=digit.press_duration_ms,
    )

    assert buffer_value.operand_a_text == "7"
    assert buffer_value.operand_b_text == ""
    assert buffer_value.operator_symbol == ""
    assert handler.buffer.operand_a_text == "7"


@pytest.mark.requirement("FR-01")
def test_process_numeric_keypress_appends_multiple_digits_in_sequence_to_operand_a():
    handler = _make_handler()

    first = _make_numeric_keypress(key_label="1", press_duration_ms=10)
    second = _make_numeric_keypress(key_label="2", press_duration_ms=20)
    third = _make_numeric_keypress(key_label="3", press_duration_ms=30)

    handler.process_numeric_keypress(
        key_label=first.key_label,
        press_duration_ms=first.press_duration_ms,
    )
    handler.process_numeric_keypress(
        key_label=second.key_label,
        press_duration_ms=second.press_duration_ms,
    )
    buffer_value = handler.process_numeric_keypress(
        key_label=third.key_label,
        press_duration_ms=third.press_duration_ms,
    )

    assert buffer_value.operand_a_text == "123"
    assert buffer_value.operand_b_text == ""
    assert buffer_value.operator_symbol == ""


@pytest.mark.requirement("FR-01")
def test_process_numeric_keypress_rejects_non_digit_input_and_reports_invalid_input():
    handler = _make_handler()

    initial_buffer = handler.buffer

    with pytest.raises(ValueError, match="Invalid numeric input"):
        handler.process_numeric_keypress(
            key_label="x",
            press_duration_ms=100,
        )

    assert handler.buffer == initial_buffer
    assert handler.last_status.startswith("invalid_input:")


@pytest.mark.requirement("UI-01")
def test_process_operator_keypress_stores_operator_after_first_operand_exists():
    handler = _make_handler()

    digit = _make_numeric_keypress(key_label="8", press_duration_ms=25)
    operator_press = _make_operator_keypress(operator_symbol="+", press_duration_ms=25)

    handler.process_numeric_keypress(
        key_label=digit.key_label,
        press_duration_ms=digit.press_duration_ms,
    )
    buffer_value = handler.process_operator_keypress(
        operator_symbol=operator_press.operator_symbol,
        press_duration_ms=operator_press.press_duration_ms,
    )

    assert buffer_value.operand_a_text == "8"
    assert buffer_value.operand_b_text == ""
    assert buffer_value.operator_symbol == "+"


@pytest.mark.requirement("UI-01")
def test_process_operator_keypress_rejects_operator_before_first_operand_and_reports_invalid_operation():
    handler = _make_handler()
    initial_buffer = handler.buffer

    with pytest.raises(
        ValueError,
        match="Operator entry requires operand_a to contain at least one digit",
    ):
        handler.process_operator_keypress(
            operator_symbol="+",
            press_duration_ms=100,
        )

    assert handler.buffer == initial_buffer
    assert handler.last_status == "invalid_operation: operator before operand_a"


@pytest.mark.requirement("UI-01")
def test_process_operator_keypress_rejects_unsupported_operator_and_reports_invalid_operation():
    handler = _make_handler()

    digit = _make_numeric_keypress(key_label="3", press_duration_ms=25)
    handler.process_numeric_keypress(
        key_label=digit.key_label,
        press_duration_ms=digit.press_duration_ms,
    )
    pre_call_buffer = handler.buffer

    with pytest.raises(ValueError, match="Invalid operator input"):
        handler.process_operator_keypress(
            operator_symbol="%",
            press_duration_ms=25,
        )

    assert handler.buffer == pre_call_buffer
    assert handler.last_status.startswith("invalid_operation:")


@pytest.mark.requirement("FR-01")
@pytest.mark.requirement("UI-01")
def test_process_numeric_keypress_appends_to_operand_b_after_operator_selected():
    handler = _make_handler()

    first_digit = _make_numeric_keypress(key_label="4", press_duration_ms=10)
    operator_press = _make_operator_keypress(operator_symbol="*", press_duration_ms=10)
    second_digit = _make_numeric_keypress(key_label="5", press_duration_ms=10)

    handler.process_numeric_keypress(
        key_label=first_digit.key_label,
        press_duration_ms=first_digit.press_duration_ms,
    )
    handler.process_operator_keypress(
        operator_symbol=operator_press.operator_symbol,
        press_duration_ms=operator_press.press_duration_ms,
    )
    buffer_value = handler.process_numeric_keypress(
        key_label=second_digit.key_label,
        press_duration_ms=second_digit.press_duration_ms,
    )

    assert buffer_value.operand_a_text == "4"
    assert buffer_value.operator_symbol == "*"
    assert buffer_value.operand_b_text == "5"


@pytest.mark.requirement("FR-05")
def test_build_operand_pair_returns_valid_expression_and_sets_ready_status():
    handler = _make_handler()

    handler.process_numeric_keypress(key_label="1", press_duration_ms=10)
    handler.process_numeric_keypress(key_label="2", press_duration_ms=10)
    handler.process_operator_keypress(operator_symbol="/", press_duration_ms=10)
    handler.process_numeric_keypress(key_label="3", press_duration_ms=10)

    operand_pair = handler.build_operand_pair()

    assert operand_pair.operand_a == 12.0
    assert operand_pair.operand_b == 3.0
    assert operand_pair.operator_symbol == "/"
    assert handler.last_status == "ExpressionReady"


@pytest.mark.requirement("FR-05")
def test_build_operand_pair_raises_or_reports_parse_error_when_expression_incomplete_without_operator():
    handler = _make_handler()

    handler.process_numeric_keypress(key_label="9", press_duration_ms=25)

    with pytest.raises(ValueError, match="Cannot emit partial expression"):
        handler.build_operand_pair()

    assert handler.last_status == "parse_error: partial expression"


@pytest.mark.requirement("FR-05")
def test_build_operand_pair_raises_or_reports_parse_error_when_second_operand_missing():
    handler = _make_handler()

    handler.process_numeric_keypress(key_label="6", press_duration_ms=10)
    handler.process_operator_keypress(operator_symbol="-", press_duration_ms=10)

    with pytest.raises(ValueError, match="Cannot emit partial expression"):
        handler.build_operand_pair()

    assert handler.last_status == "parse_error: partial expression"


@pytest.mark.requirement("FR-01")
@pytest.mark.requirement("UI-01")
def test_reset_clears_buffer_contents():
    handler = _make_handler()

    handler.process_numeric_keypress(key_label="7", press_duration_ms=10)
    handler.process_operator_keypress(operator_symbol="+", press_duration_ms=10)
    handler.process_numeric_keypress(key_label="8", press_duration_ms=10)

    handler.reset()

    assert handler.buffer.operand_a_text == ""
    assert handler.buffer.operand_b_text == ""
    assert handler.buffer.operator_symbol == ""


@pytest.mark.requirement("FR-01")
def test_buffer_property_exposes_current_buffer_state():
    handler = _make_handler()

    handler.process_numeric_keypress(key_label="2", press_duration_ms=15)
    current = handler.buffer

    assert current.operand_a_text == "2"
    assert current.operand_b_text == ""
    assert current.operator_symbol == ""


@pytest.mark.requirement("FR-05")
def test_last_status_property_exposes_status_after_parse_error():
    handler = _make_handler()

    with pytest.raises(ValueError):
        handler.build_operand_pair()

    assert handler.last_status == "parse_error: partial expression"