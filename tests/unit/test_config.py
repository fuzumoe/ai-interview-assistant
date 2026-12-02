import pytest
from pydantic import SecretStr, ValidationError

from config import Settings


@pytest.fixture
def settings_values(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    for name in ("OPENAI_API_KEY", "OPENROUTER_BASE_URL", "OPENROUTER_MODEL"):
        monkeypatch.delenv(name, raising=False)
    return {
        "openai_api_key": "unit-test-key",
        "openrouter_base_url": "https://example.test/api",
        "openrouter_model": "test/model",
    }


def test_settings_stores_api_key_as_a_secret(settings_values: dict[str, str]) -> None:
    settings = Settings.model_validate({**settings_values, "_env_file": None})

    assert isinstance(settings.openai_api_key, SecretStr)
    assert settings.openai_api_key.get_secret_value() == "unit-test-key"
    assert "unit-test-key" not in repr(settings)
    assert settings.openrouter_base_url == "https://example.test/api"
    assert settings.openrouter_model == "test/model"


def test_settings_uses_default_openrouter_base_url(
    settings_values: dict[str, str],
) -> None:
    del settings_values["openrouter_base_url"]

    settings = Settings.model_validate({**settings_values, "_env_file": None})

    assert settings.openrouter_base_url == "https://openrouter.ai/api/v1"


@pytest.mark.parametrize("field", ["openai_api_key", "openrouter_model"])
@pytest.mark.parametrize("value", [None, ""])
def test_settings_rejects_missing_or_empty_required_fields(
    field: str, value: str | None, settings_values: dict[str, str]
) -> None:
    if value is None:
        del settings_values[field]
    else:
        settings_values[field] = value

    with pytest.raises(ValidationError) as exc_info:
        Settings.model_validate({**settings_values, "_env_file": None})

    assert any(error["loc"] == (field,) for error in exc_info.value.errors())
