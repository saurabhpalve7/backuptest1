"""
ASPICE Traceability Header
--------------------------
Software Unit ID: APIConfiguration
Requirement IDs: [FR-01, UI-01]
"""

from __future__ import annotations

import re
import time

from models import APIKeyData, APIKeyInputData, ValidationError, ValidationErrorInfo


class APIConfiguration:
    """Validates and stores API key in Streamlit session state-compatible memory."""

    API_KEY_PATTERN = re.compile(r"^[A-Za-z0-9]+$")

    # REQ_REF: FR-01 | DESC: Accept and store user-provided API key after validation.
    # REQ_REF: UI-01 | DESC: Support save-action driven API key configuration workflow.
    def validate_and_store(self, raw_api_key: str, session_store: dict) -> APIKeyData:
        start_time = time.perf_counter()
        input_data = APIKeyInputData(api_key=raw_api_key)
        normalized_key = input_data.api_key.strip()

        if len(normalized_key) != 64 or not self.API_KEY_PATTERN.fullmatch(normalized_key):
            raise ValidationError(
                ValidationErrorInfo(
                    code="INVALID_API_KEY_FORMAT",
                    message="API key must be exactly 64 alphanumeric characters.",
                    details="Trimmed API key failed exact-length or character-set validation.",
                )
            )

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        if elapsed_ms >= 20.0:
            raise ValidationError(
                ValidationErrorInfo(
                    code="API_KEY_VALIDATION_TIMEOUT",
                    message="API key validation exceeded time budget.",
                    details=f"Measured {elapsed_ms:.3f} ms.",
                )
            )

        validated = APIKeyData(api_key=normalized_key)
        session_store["validated_api_key"] = validated.api_key
        return validated
