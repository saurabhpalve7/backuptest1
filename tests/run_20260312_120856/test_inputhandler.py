import pytest

from InputHandler import InputHandler
from models import NumericKeyPressType, OperatorKeyPressType, OperandPairType, InputHandlerState, OperationCode


def _digit_payload(digit: int) -> NumericKeyPressType:
    return NumericKeyPressType(digit=digit, keypress_id=str(digit))


def _enter_digits(handler: InputHandler, digits):
    for d in digits:
        handler.handle_numeric_keypress(_digit_payload(d))


@pytest.mark.requirement("FR-01")
def test_numeric_keypress_appends_digits_to_first_operand_buffer_and_updates_state():
    handler = InputHandler()

    handler.handle_numeric_keypress(NumericKeyPressType(digit=1, keypress_id="1"))
    handler.handle_numeric_keypress(NumericKeyPressType(digit=2, keypress_id="2"))
    handler.handle_numeric_keypress(NumericKeyPressType(digit=3, keypress_id="3"))

    state = handler.state
    display = handler.get_display_buffer()

    assert isinstance(state, InputHandlerState)
    assert isinstance(display, str)
    assert state.operand_a_buffer == "123"
    assert state.operand_b_buffer == ""
    assert display == "123"
    assert handler.selected_operator() is None
    assert handler.has_complete_input() is False


@pytest.mark.requirement("FR-01")
def test_numeric_keypress_appends_digits_to_second_operand_after_operator_selection():
    handler = InputHandler()

    _enter_digits(handler, [4, 5])
    handler.handle_operator_keypress(OperatorKeyPressType(operator_code=OperationCode.ADD))
    _enter_digits(handler, [6, 7])

    state = handler.state
    display = handler.get_display_buffer()

    assert isinstance(state, InputHandlerState)
    assert state.operand_a_buffer == "45"
    assert state.operand_b_buffer == "67"
    assert handler.selected_operator() == OperationCode.ADD
    assert isinstance(display, str)
    assert "45" in display
    assert "67" in display
    assert handler.has_complete_input() is True


@pytest.mark.requirement("FR-01")
def test_invalid_numeric_payload_model_rejects_out_of_range_digit():
    with pytest.raises(Exception):
        NumericKeyPressType(digit=10, keypress_id="10")


@pytest.mark.requirement("FR-01")
def test_invalid_numeric_payload_model_rejects_mismatched_digit_and_keypress_id():
    with pytest.raises(Exception):
        NumericKeyPressType(digit=3, keypress_id="4")


@pytest.mark.requirement("FR-01")
def test_invalid_numeric_payload_model_rejects_non_digit_keypress_id():
    with pytest.raises(Exception):
        NumericKeyPressType(digit=1, keypress_id="a")


@pytest.mark.requirement("FR-01")
def test_build_operand_pair_suppressed_when_input_context_incomplete_after_only_first_operand():
    handler = InputHandler()
    _enter_digits(handler, [8, 9])

    assert handler.has_complete_input() is False
    with pytest.raises(Exception):
        handler.build_operand_pair()


@pytest.mark.requirement("UI-01")
def test_operator_keypress_stores_selected_operator_and_transitions_to_second_operand_collection():
    handler = InputHandler()
    _enter_digits(handler, [1, 2])

    handler.handle_operator_keypress(OperatorKeyPressType(operator_code=OperationCode.MULTIPLY))

    state = handler.state
    display = handler.get_display_buffer()

    assert isinstance(state, InputHandlerState)
    assert state.operand_a_buffer == "12"
    assert state.operand_b_buffer == ""
    assert handler.selected_operator() == OperationCode.MULTIPLY
    assert handler.has_complete_input() is False
    assert isinstance(display, str)
    assert "12" in display
    assert "*" in display


@pytest.mark.requirement("UI-01")
def test_build_operand_pair_returns_complete_operand_pair_preserving_entry_order():
    handler = InputHandler()
    _enter_digits(handler, [1, 2])
    handler.handle_operator_keypress(OperatorKeyPressType(operator_code=OperationCode.SUBTRACT))
    _enter_digits(handler, [3, 4])

    assert handler.has_complete_input() is True

    pair = handler.build_operand_pair()

    assert isinstance(pair, OperandPairType)
    assert pair.operand_a == 12.0
    assert pair.operand_b == 34.0
    assert pair.operator_code == OperationCode.SUBTRACT


@pytest.mark.requirement("UI-01")
def test_invalid_operator_sequence_raises_when_no_first_operand_has_been_collected():
    handler = InputHandler()

    with pytest.raises(Exception):
        handler.handle_operator_keypress(OperatorKeyPressType(operator_code=OperationCode.DIVIDE))


@pytest.mark.requirement("UI-01")
def test_invalid_operator_payload_model_rejects_unsupported_operator_value():
    with pytest.raises(Exception):
        OperatorKeyPressType(operator_code="%")  # type: ignore[arg-type]


@pytest.mark.requirement("UI-01")
def test_reset_clears_buffers_operator_and_complete_input_status():
    handler = InputHandler()
    _enter_digits(handler, [9])
    handler.handle_operator_keypress(OperatorKeyPressType(operator_code=OperationCode.ADD))
    _enter_digits(handler, [1])

    assert handler.has_complete_input() is True

    handler.reset()

    state = handler.state
    display = handler.get_display_buffer()

    assert isinstance(state, InputHandlerState)
    assert state.operand_a_buffer == ""
    assert state.operand_b_buffer == ""
    assert state.operator_code is None
    assert handler.selected_operator() is None
    assert handler.has_complete_input() is False
    assert isinstance(display, str)
    assert display == ""


@pytest.mark.requirement("FR-01")
def test_state_property_exposes_default_ready_state_on_initialization():
    handler = InputHandler()

    state = handler.state

    assert isinstance(state, InputHandlerState)
    assert state.state_name == "ReadyForInput"
    assert state.operand_a_buffer == ""
    assert state.operand_b_buffer == ""
    assert state.operator_code is None
    assert handler.selected_operator() is None
    assert handler.has_complete_input() is False


@pytest.mark.requirement("UI-01")
def test_selected_operator_returns_none_initially_and_operator_after_selection():
    handler = InputHandler()

    assert handler.selected_operator() is None

    _enter_digits(handler, [7])
    handler.handle_operator_keypress(OperatorKeyPressType(operator_code=OperationCode.DIVIDE))

    selected = handler.selected_operator()
    assert selected == OperationCode.DIVIDE


@pytest.mark.requirement("FR-01")
def test_build_operand_pair_suppressed_when_operator_selected_but_second_operand_missing():
    handler = InputHandler()
    _enter_digits(handler, [5])
    handler.handle_operator_keypress(OperatorKeyPressType(operator_code=OperationCode.ADD))

    assert handler.has_complete_input() is False
    with pytest.raises(Exception):
        handler.build_operand_pair()