from pathlib import Path

import pytest
from pydantic import ValidationError

from config import Settings


@pytest.fixture
def isolated_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    for name in ("OPENAI_API_KEY", "OPENROUTER_BASE_URL", "OPENROUTER_MODEL"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


def test_loads_settings_from_dotenv(isolated_environment: Path) -> None:
    (isolated_environment / ".env").write_text(
        "OPENAI_API_KEY=dotenv-key\n"
        "OPENROUTER_BASE_URL=https://dotenv.example/api\n"
        "OPENROUTER_MODEL=dotenv/model\n"
        "UNRELATED_SETTING=ignored\n",
        encoding="utf-8",
    )

    settings = Settings()

    assert settings.openai_api_key.get_secret_value() == "dotenv-key"
    assert settings.openrouter_base_url == "https://dotenv.example/api"
    assert settings.openrouter_model == "dotenv/model"
    assert "dotenv-key" not in repr(settings)


def test_environment_overrides_dotenv(
    isolated_environment: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (isolated_environment / ".env").write_text(
        "OPENAI_API_KEY=dotenv-key\n"
        "OPENROUTER_BASE_URL=https://dotenv.example/api\n"
        "OPENROUTER_MODEL=dotenv/model\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("OPENAI_API_KEY", "environment-key")
    monkeypatch.setenv("OPENROUTER_BASE_URL", "https://environment.example/api")
    monkeypatch.setenv("OPENROUTER_MODEL", "environment/model")

    settings = Settings()

    assert settings.openai_api_key.get_secret_value() == "environment-key"
    assert settings.openrouter_base_url == "https://environment.example/api"
    assert settings.openrouter_model == "environment/model"


def test_environment_settings_use_default_base_url_when_omitted(
    isolated_environment: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "environment-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "environment/model")

    assert Settings().openrouter_base_url == "https://openrouter.ai/api/v1"


@pytest.mark.parametrize(
    ("name", "field"),
    [
        ("OPENAI_API_KEY", "openai_api_key"),
        ("OPENROUTER_MODEL", "openrouter_model"),
    ],
)
@pytest.mark.parametrize("value", [None, ""])
def test_missing_or_empty_environment_setting_is_rejected(
    name: str,
    field: str,
    value: str | None,
    isolated_environment: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    values = {
        "OPENAI_API_KEY": "environment-key",
        "OPENROUTER_BASE_URL": "https://environment.example/api",
        "OPENROUTER_MODEL": "environment/model",
    }
    if value is None:
        del values[name]
    else:
        values[name] = value
    for key, setting in values.items():
        monkeypatch.setenv(key, setting)

    with pytest.raises(ValidationError) as exc_info:
        Settings()

    assert any(error["loc"] == (field,) for error in exc_info.value.errors())
