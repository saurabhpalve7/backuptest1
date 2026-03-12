# SWE.4 Unit Test Execution Results

**Run Session:** `run_20260312_120856`
**Timestamp:** `2026-03-12T11:10:34Z`
**Tests Directory:** `run_20260312_120856`

## Summary

| Total | Passed | Failed (Source Bug) | Failed (Test Error) | Skipped |
| 41 | 40 | 1 | 0 | 0 |

## Test Results

### Requirement: ER-01

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_to_error_message_returns_error_message_for_invalid_operation | Passed | - |
| test_to_error_message_returns_divide_by_zero_mapping | Passed | - |
| test_to_error_message_returns_invalid_input_mapping | Passed | - |
| test_to_error_message_ignores_ok_result_for_message_generation | Passed | - |
| test_to_error_message_is_deterministic_for_same_invalid_operation_input | Passed | - |
| test_to_error_message_rejects_invalid_payload_when_error_flag_not_allowed | Passed | - |
| test_to_error_message_rejects_inconsistent_ok_status_with_error_flag_one | Passed | - |
| test_to_error_message_rejects_inconsistent_error_status_with_error_flag_zero | Passed | - |
| test_to_error_message_rejects_non_finite_result_value | Passed | - |
| test_to_error_message_rejects_out_of_range_result_value | Passed | - |
| test_to_error_message_output_contract_for_invalid_operation_is_user_presentable | Passed | - |

### Requirement: FR-01

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_numeric_keypress_appends_digits_to_first_operand_buffer_and_updates_state | Passed | - |
| test_numeric_keypress_appends_digits_to_second_operand_after_operator_selection | Passed | - |
| test_invalid_numeric_payload_model_rejects_out_of_range_digit | Passed | - |
| test_invalid_numeric_payload_model_rejects_mismatched_digit_and_keypress_id | Passed | - |
| test_invalid_numeric_payload_model_rejects_non_digit_keypress_id | Passed | - |
| test_build_operand_pair_suppressed_when_input_context_incomplete_after_only_first_operand | Passed | - |
| test_state_property_exposes_default_ready_state_on_initialization | Passed | - |
| test_build_operand_pair_suppressed_when_operator_selected_but_second_operand_missing | Passed | - |

### Requirement: FR-02

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_calculate_addition_happy_path_returns_ok_result | Passed | - |
| test_calculate_addition_with_negative_operand_returns_ok_result | Passed | - |
| test_calculate_addition_rejects_non_finite_operand_during_payload_validation | Passed | - |
| test_calculate_addition_rejects_out_of_range_operand_during_payload_validation | Passed | - |

### Requirement: FR-03

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_calculate_subtraction_happy_path_returns_ok_result | Passed | - |
| test_calculate_subtraction_with_negative_result_returns_ok_result | Passed | - |
| test_calculate_subtraction_rejects_nan_operand_during_payload_validation | Passed | - |
| test_calculate_subtraction_rejects_invalid_operator_during_payload_validation | Passed | - |

### Requirement: FR-04

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_calculate_multiplication_happy_path_returns_ok_result | Passed | - |
| test_calculate_multiplication_by_zero_returns_ok_result | Passed | - |
| test_calculate_multiplication_rejects_operand_below_min_range_during_payload_validation | Passed | - |
| test_calculate_multiplication_rejects_extra_field_during_payload_validation | Passed | - |

### Requirement: FR-05

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_calculate_division_happy_path_returns_ok_result | Passed | - |
| test_calculate_division_by_zero_returns_divide_by_zero_status | Passed | - |
| test_calculate_division_by_negative_value_returns_ok_result | Passed | - |
| test_calculate_division_rejects_malformed_payload_type | Passed | - |

### Requirement: UI-01

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_operator_keypress_stores_selected_operator_and_transitions_to_second_operand_collection | Passed | - |
| test_build_operand_pair_returns_complete_operand_pair_preserving_entry_order | Passed | - |
| test_invalid_operator_sequence_raises_when_no_first_operand_has_been_collected | Passed | - |
| test_invalid_operator_payload_model_rejects_unsupported_operator_value | Passed | - |
| test_selected_operator_returns_none_initially_and_operator_after_selection | Passed | - |
| test_reset_clears_buffers_operator_and_complete_input_status | Failed (Bug) | `AssertionError: assert '0' == ''` |

---

## Failure Details

### test_reset_clears_buffers_operator_and_complete_input_status (Req: UI-01)

- **Status**: Failed (Bug)

**Message:** `AssertionError: assert '0' == ''
  
  + 0`

<details><summary>Traceback</summary>

```python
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
>       assert display == ""
E       AssertionError: assert '0' == ''
E         
E         + 0

test_inputhandler.py:157: AssertionError
```
</details>

