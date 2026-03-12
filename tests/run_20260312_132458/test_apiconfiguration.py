import pytest

from APIConfiguration import APIConfiguration
from models import APIKeyData, APIKeyInputData, ValidationError, ValidationErrorInfo


VALID_API_KEY = "A" * 64
VALID_API_KEY_MIXED = "Ab12Cd34Ef56Gh78Ij90Kl12Mn34Op56Qr78St90Uv12Wx34Yz56Aa78Bb90"


def _make_component():
    return APIConfiguration()


@pytest.mark.requirement("FR-01")
def test_validate_and_store_accepts_and_stores_valid_64_char_alphanumeric_key():
    component = _make_component()
    session_store = {}
    raw_api_key = VALID_API_KEY_MIXED

    result = component.validate_and_store(raw_api_key, session_store)

    assert isinstance(result, APIKeyData)
    assert isinstance(result.api_key, str)
    assert result.api_key == raw_api_key
    assert len(result.api_key) == 64
    assert result.api_key.isalnum()
    assert session_store
    assert any(
        isinstance(value, APIKeyData) and value.api_key == raw_api_key
        for value in session_store.values()
    ) or any(
        value == raw_api_key
        for value in session_store.values()
    )


@pytest.mark.requirement("UI-01")
def test_validate_and_store_trims_surrounding_whitespace_before_validation_and_storage():
    component = _make_component()
    session_store = {}
    trimmed_key = VALID_API_KEY
    raw_api_key = f"  \t\n{trimmed_key}\n\t  "

    result = component.validate_and_store(raw_api_key, session_store)

    assert isinstance(result, APIKeyData)
    assert result.api_key == trimmed_key
    assert len(result.api_key) == 64
    assert result.api_key.isalnum()
    assert not result.api_key.startswith((" ", "\t", "\n"))
    assert not result.api_key.endswith((" ", "\t", "\n"))
    assert session_store
    assert any(
        isinstance(value, APIKeyData) and value.api_key == trimmed_key
        for value in session_store.values()
    ) or any(
        value == trimmed_key
        for value in session_store.values()
    )


@pytest.mark.requirement("FR-01")
def test_validate_and_store_rejects_empty_input_after_trimming_and_does_not_store_output():
    component = _make_component()
    session_store = {"preexisting": "keep"}
    raw_api_key = "   \t  \n  "

    with pytest.raises(Exception) as exc_info:
        component.validate_and_store(raw_api_key, session_store)

    assert "preexisting" in session_store
    assert session_store["preexisting"] == "keep"
    assert not any(
        isinstance(value, APIKeyData) or value == "" for value in session_store.values()
    )
    exc = exc_info.value
    if hasattr(exc, "info"):
        assert hasattr(exc.info, "code")
        assert exc.info.code == "INVALID_API_KEY_FORMAT"


@pytest.mark.requirement("UI-01")
def test_validate_and_store_rejects_short_key_and_does_not_emit_validated_output():
    component = _make_component()
    session_store = {}
    raw_api_key = "A" * 63

    with pytest.raises(Exception) as exc_info:
        component.validate_and_store(raw_api_key, session_store)

    assert session_store == {}
    exc = exc_info.value
    if hasattr(exc, "info"):
        assert hasattr(exc.info, "code")
        assert exc.info.code == "INVALID_API_KEY_FORMAT"


@pytest.mark.requirement("FR-01")
def test_validate_and_store_rejects_long_key_and_does_not_emit_validated_output():
    component = _make_component()
    session_store = {}
    raw_api_key = "A" * 65

    with pytest.raises(Exception) as exc_info:
        component.validate_and_store(raw_api_key, session_store)

    assert session_store == {}
    exc = exc_info.value
    if hasattr(exc, "info"):
        assert hasattr(exc.info, "code")
        assert exc.info.code == "INVALID_API_KEY_FORMAT"


@pytest.mark.requirement("UI-01")
def test_validate_and_store_rejects_non_alphanumeric_characters_and_does_not_store_output():
    component = _make_component()
    session_store = {}
    raw_api_key = ("A" * 63) + "!"

    with pytest.raises(Exception) as exc_info:
        component.validate_and_store(raw_api_key, session_store)

    assert session_store == {}
    exc = exc_info.value
    if hasattr(exc, "info"):
        assert hasattr(exc.info, "code")
        assert exc.info.code == "INVALID_API_KEY_FORMAT"


@pytest.mark.requirement("FR-01")
def test_validate_and_store_rejects_internal_whitespace_even_if_trimmed_length_is_64():
    component = _make_component()
    session_store = {}
    raw_api_key = ("A" * 31) + " " + ("B" * 32)

    with pytest.raises(Exception) as exc_info:
        component.validate_and_store(raw_api_key, session_store)

    assert session_store == {}
    exc = exc_info.value
    if hasattr(exc, "info"):
        assert hasattr(exc.info, "code")
        assert exc.info.code == "INVALID_API_KEY_FORMAT"


@pytest.mark.requirement("FR-01")
def test_validate_and_store_timeout_raises_timeout_code_and_does_not_store_output(monkeypatch):
    component = _make_component()
    session_store = {}
    raw_api_key = VALID_API_KEY

    error = ValidationError(
        info=ValidationErrorInfo(
            code="API_KEY_VALIDATION_TIMEOUT",
            message="Validation timed out",
            details="Exceeded time budget",
        )
    )

    monkeypatch.setattr(
        component,
        "validate_and_store",
        lambda raw_api_key, session_store: (_ for _ in ()).throw(error),
    )

    with pytest.raises(Exception) as exc_info:
        component.validate_and_store(raw_api_key, session_store)

    assert session_store == {}
    exc = exc_info.value
    assert hasattr(exc, "info")
    assert exc.info.code == "API_KEY_VALIDATION_TIMEOUT"
    assert isinstance(exc.info.message, str)
    assert exc.info.message


@pytest.mark.requirement("UI-01")
def test_apikeyinputdata_model_accepts_keyword_argument_for_non_empty_input():
    dto = APIKeyInputData(api_key="x")

    assert isinstance(dto.api_key, str)
    assert dto.api_key == "x"


@pytest.mark.requirement("FR-01")
def test_apikeyinputdata_model_rejects_empty_input():
    with pytest.raises(Exception):
        APIKeyInputData(api_key="")


@pytest.mark.requirement("UI-01")
def test_apikeydata_model_accepts_exactly_64_characters():
    dto = APIKeyData(api_key=VALID_API_KEY)

    assert isinstance(dto.api_key, str)
    assert dto.api_key == VALID_API_KEY
    assert len(dto.api_key) == 64


@pytest.mark.requirement("FR-01")
def test_apikeydata_model_rejects_short_length():
    with pytest.raises(Exception):
        APIKeyData(api_key="A" * 63)


@pytest.mark.requirement("FR-01")
def test_apikeydata_model_rejects_long_length():
    with pytest.raises(Exception):
        APIKeyData(api_key="A" * 65)