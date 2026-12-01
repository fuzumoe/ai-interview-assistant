import pytest
from pydantic import SecretStr, ValidationError

from config import Settings


def test_settings_stores_api_key_as_a_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    settings = Settings(_env_file=None, openai_api_key="unit-test-key")

    assert isinstance(settings.openai_api_key, SecretStr)
    assert settings.openai_api_key.get_secret_value() == "unit-test-key"
    assert "unit-test-key" not in repr(settings)


@pytest.mark.parametrize("api_key", [None, ""])
def test_settings_rejects_missing_or_empty_api_key(
    api_key: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    with pytest.raises(ValidationError):
        if api_key is None:
            Settings(_env_file=None)
        else:
            Settings(_env_file=None, openai_api_key=api_key)
