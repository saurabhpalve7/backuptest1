import pytest

from inputhandler import InputHandler


@pytest.mark.requirement("UI-01")
def test_process_operator_keypress_rejects_operator_before_first_operand():
    handler = InputHandler()

    with pytest.raises(
        ValueError,
        match="Operator entry requires operand_a to contain at least one digit",
    ):
        handler.process_operator_keypress("-", 100)

    assert handler.last_status == "invalid_operation: operator before operand_a"