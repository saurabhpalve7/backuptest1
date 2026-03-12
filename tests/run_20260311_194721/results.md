# SWE.4 Unit Test Execution Results

**Run Session:** `run_20260311_194721`
**Timestamp:** `2026-03-11T18:50:47Z`
**Tests Directory:** `run_20260311_194721`

## Summary

| Total | Passed | Failed (Source Bug) | Failed (Test Error) | Skipped |
| 50 | 48 | 1 | 1 | 0 |

## Test Results

### Requirement: ER-01

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_compute_invalid_operator_returns_error_with_deterministic_code_1002_when_bypassing_model_validation | Passed | - |
| test_compute_invalid_operator_with_wrong_length_is_rejected_at_model_creation | Passed | - |
| test_compute_invalid_operator_empty_string_is_rejected_at_model_creation | Passed | - |
| test_compute_error_result_respects_contract_for_invalid_operator | Passed | - |
| test_render_result_rejects_invalid_calculation_result_status_error_code_combination | Passed | - |
| test_render_result_rejects_error_status_with_zero_error_code | Passed | - |
| test_render_result_rejects_non_finite_result_value | Passed | - |
| test_render_result_rejects_out_of_range_error_code | Passed | - |
| test_render_error_rejects_empty_message_text | Passed | - |
| test_render_error_rejects_too_long_message_text | Passed | - |
| test_render_error_rejects_out_of_range_error_code | Passed | - |
| test_render_result_and_render_error_outputs_respect_visual_output_contract | Passed | - |
| test_build_error_message_returns_none_for_successful_result | Passed | - |
| test_build_error_message_maps_known_error_code_to_error_message | Passed | - |
| test_build_error_message_falls_back_for_unknown_error_code | Passed | - |
| test_render_error_with_none_still_returns_error_oriented_visual_output | Failed (Bug) | `AssertionError: assert <DisplayMode.RESULT: 'result'> == <DisplayMode.ERROR: 'error'>` |

### Requirement: FR-01

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_process_numeric_keypress_appends_digit_to_operand_a_when_no_operator_selected | Passed | - |
| test_process_numeric_keypress_appends_multiple_digits_in_sequence_to_operand_a | Passed | - |
| test_process_numeric_keypress_rejects_non_digit_input_and_reports_invalid_input | Passed | - |
| test_process_numeric_keypress_appends_to_operand_b_after_operator_selected | Passed | - |
| test_reset_clears_buffer_contents | Passed | - |
| test_buffer_property_exposes_current_buffer_state | Passed | - |

### Requirement: FR-02

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_compute_addition_returns_ok_and_sum_for_positive_numbers | Passed | - |
| test_compute_addition_returns_ok_and_sum_for_negative_and_positive_numbers | Passed | - |
| test_compute_addition_rejects_non_finite_operand_at_model_creation | Passed | - |

### Requirement: FR-03

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_compute_subtraction_returns_ok_and_difference | Passed | - |
| test_compute_subtraction_returns_ok_and_negative_result_when_second_is_larger | Passed | - |
| test_compute_subtraction_rejects_out_of_range_operand_at_model_creation | Passed | - |

### Requirement: FR-04

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_compute_multiplication_returns_ok_and_product | Passed | - |
| test_compute_multiplication_returns_zero_when_operand_is_zero | Passed | - |
| test_compute_multiplication_rejects_nan_operand_at_model_creation | Passed | - |

### Requirement: FR-05

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_compute_division_returns_ok_and_quotient | Passed | - |
| test_compute_division_returns_ok_for_negative_quotient | Passed | - |
| test_compute_division_by_zero_returns_error_with_deterministic_code_1001 | Passed | - |
| test_compute_division_by_zero_never_returns_ok_or_success_error_code | Passed | - |
| test_render_error_for_division_by_zero_message_displays_error_mode | Passed | - |
| test_build_error_message_handles_division_by_zero_error_result | Passed | - |
| test_build_operand_pair_returns_valid_expression_and_sets_ready_status | Passed | - |
| test_build_operand_pair_raises_or_reports_parse_error_when_expression_incomplete_without_operator | Passed | - |
| test_build_operand_pair_raises_or_reports_parse_error_when_second_operand_missing | Passed | - |
| test_last_status_property_exposes_status_after_parse_error | Passed | - |
| test_build_error_message_rejects_result_value_below_minimum_boundary | Failed (Test Error) | `Failed: DID NOT RAISE <class 'pydantic_core._pydantic_core.ValidationError'>` |

### Requirement: UI-01

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_process_operator_keypress_stores_operator_after_first_operand_exists | Passed | - |
| test_process_operator_keypress_rejects_operator_before_first_operand_and_reports_invalid_operation | Passed | - |
| test_process_operator_keypress_rejects_unsupported_operator_and_reports_invalid_operation | Passed | - |

### Requirement: UI-02

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_render_result_with_ok_status_returns_result_visual_output | Passed | - |
| test_render_result_with_error_status_suppresses_numeric_output_and_returns_none_or_non_result | Passed | - |
| test_render_error_with_explicit_error_message_returns_error_visual_output | Passed | - |
| test_render_result_preserves_last_valid_result_when_followed_by_error_result | Passed | - |
| test_render_result_accepts_boundary_finite_values | Passed | - |

---

## Failure Details

### test_render_error_with_none_still_returns_error_oriented_visual_output (Req: ER-01)

- **Status**: Failed (Bug)

**Message:** `AssertionError: assert <DisplayMode.RESULT: 'result'> == <DisplayMode.ERROR: 'error'>
  
  - error
  + result`

<details><summary>Traceback</summary>

```python
@pytest.mark.requirement("ER-01")
    def test_render_error_with_none_still_returns_error_oriented_visual_output():
        unit = DisplayUnit()
    
        output = unit.render_error(None)
    
        assert isinstance(output, VisualOutputType)
        assert isinstance(output.display_text, str)
        assert 1 <= len(output.display_text) <= 128
>       assert output.display_mode == DisplayMode.ERROR
E       AssertionError: assert <DisplayMode.RESULT: 'result'> == <DisplayMode.ERROR: 'error'>
E         
E         - error
E         + result

test_displayunit.py:141: AssertionError
```
</details>


### test_build_error_message_rejects_result_value_below_minimum_boundary (Req: FR-05)

- **Status**: Failed (Test Error)

**Message:** `Failed: DID NOT RAISE <class 'pydantic_core._pydantic_core.ValidationError'>`

<details><summary>Traceback</summary>

```python
@pytest.mark.requirement("FR-05")
    def test_build_error_message_rejects_result_value_below_minimum_boundary():
>       with pytest.raises(ValidationError):
E       Failed: DID NOT RAISE <class 'pydantic_core._pydantic_core.ValidationError'>

test_errorhandler.py:81: Failed
```
</details>

