# SWE.4 Unit Test Execution Results

**Run Session:** `run_20260311_193848`
**Timestamp:** `2026-03-11T18:42:15Z`
**Tests Directory:** `run_20260311_193848`

## Summary

| Total | Passed | Failed (Source Bug) | Failed (Test Error) | Skipped |
| 48 | 47 | 1 | 0 | 0 |

## Test Results

### Requirement: ER-01

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_compute_returns_invalid_operator_error_code_1002_when_bypassing_model_validation | Passed | - |
| test_compute_returns_error_for_unsupported_operator_not_equal_to_ok | Passed | - |
| test_compute_invalid_input_model_rejects_extra_fields_at_instantiation | Passed | - |
| test_compute_invalid_operator_model_instantiation_fails_before_execution | Passed | - |
| test_render_error_with_explicit_error_message_returns_error_visual_output | Passed | - |
| test_render_error_with_warning_severity_still_produces_error_oriented_visual_output | Passed | - |
| test_render_result_preserves_last_valid_result_when_error_status_received_without_error_message | Passed | - |
| test_render_error_without_error_message_uses_fallback_or_preserved_display_content | Passed | - |
| test_invalid_error_message_rejects_empty_message_text | Passed | - |
| test_invalid_error_message_rejects_too_large_error_code | Passed | - |
| test_render_error_output_contract_is_respected_for_valid_input | Passed | - |
| test_build_error_message_returns_error_message_for_known_error | Passed | - |
| test_build_error_message_maps_unknown_error_code_to_generic_invalid_operation | Passed | - |
| test_build_error_message_ignores_ok_status_and_returns_none | Passed | - |
| test_build_error_message_rejects_invalid_ok_status_with_nonzero_error_code | Passed | - |
| test_build_error_message_rejects_invalid_error_status_with_zero_error_code | Passed | - |

### Requirement: FR-02

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_compute_addition_returns_ok_with_correct_sum | Passed | - |
| test_compute_addition_supports_negative_operands | Passed | - |
| test_compute_addition_rejects_non_finite_operand_in_input_model | Passed | - |
| test_compute_addition_rejects_out_of_range_operand_in_input_model | Passed | - |
| test_invalid_calculation_result_rejects_ok_status_with_nonzero_error_code | Passed | - |

### Requirement: FR-03

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_compute_subtraction_returns_ok_with_correct_difference | Passed | - |
| test_compute_subtraction_supports_negative_result | Passed | - |
| test_compute_subtraction_rejects_invalid_operator_length_in_input_model | Passed | - |
| test_compute_subtraction_rejects_nan_operand_in_input_model | Passed | - |

### Requirement: FR-04

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_compute_multiplication_returns_ok_with_correct_product | Passed | - |
| test_compute_multiplication_with_zero_returns_zero_ok | Passed | - |
| test_compute_multiplication_rejects_invalid_operator_symbol_in_input_model | Passed | - |
| test_compute_multiplication_rejects_operand_below_minimum_range | Passed | - |

### Requirement: FR-05

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_compute_division_returns_ok_with_correct_quotient | Passed | - |
| test_compute_division_handles_negative_operands | Passed | - |
| test_compute_division_by_zero_returns_error_with_code_1001 | Passed | - |
| test_compute_division_by_zero_does_not_report_ok | Passed | - |
| test_render_result_with_error_status_never_renders_numeric_output_and_may_defer | Passed | - |
| test_invalid_calculation_result_rejects_error_status_with_zero_error_code | Passed | - |
| test_build_error_message_handles_division_by_zero_error | Passed | - |
| test_build_error_message_does_not_emit_error_message_for_successful_division | Passed | - |
| test_calculation_result_rejects_error_code_below_allowed_range | Passed | - |
| test_calculation_result_rejects_error_code_above_allowed_range | Passed | - |
| test_calculation_result_rejects_non_finite_result_value | Passed | - |

### Requirement: UI-01

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_process_operator_keypress_rejects_operator_before_first_operand | Passed | - |

### Requirement: UI-02

| Test Case | Status | Notes |
|-----------|--------|-------|
| test_render_result_with_ok_status_returns_visual_output_for_user_visible_result | Passed | - |
| test_render_result_with_ok_status_for_addition_like_result_displays_numeric_content | Passed | - |
| test_render_result_with_ok_status_for_subtraction_like_result_displays_negative_numeric_content | Passed | - |
| test_render_result_with_ok_status_for_multiplication_like_result_displays_zero_numeric_content | Passed | - |
| test_invalid_calculation_result_rejects_non_finite_result_value | Passed | - |
| test_render_result_output_contract_is_respected_for_valid_ok_input | Passed | - |
| test_invalid_calculation_result_rejects_out_of_range_result_value | Failed (Bug) | `Failed: DID NOT RAISE <class 'Exception'>` |

---

## Failure Details

### test_invalid_calculation_result_rejects_out_of_range_result_value (Req: UI-02)

- **Status**: Failed (Bug)

**Message:** `Failed: DID NOT RAISE <class 'Exception'>`

<details><summary>Traceback</summary>

```python
@pytest.mark.requirement("UI-02")
    def test_invalid_calculation_result_rejects_out_of_range_result_value():
>       with pytest.raises(Exception):
E       Failed: DID NOT RAISE <class 'Exception'>

test_displayunit.py:239: Failed
```
</details>

