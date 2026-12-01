from pathlib import Path

import pytest
from pydantic import ValidationError

from config import Settings


def test_loads_api_key_from_dotenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    (tmp_path / ".env").write_text(
        "OPENAI_API_KEY=dotenv-key\nUNRELATED_SETTING=ignored\n",
        encoding="utf-8",
    )

    settings: Settings = Settings()

    assert settings.openai_api_key.get_secret_value() == "dotenv-key"
    assert "dotenv-key" not in repr(settings)


def test_environment_overrides_dotenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("OPENAI_API_KEY=dotenv-key\n", encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", "environment-key")

    settings = Settings()
    assert settings.openai_api_key.get_secret_value() == "environment-key"


@pytest.mark.parametrize("value", [None, ""])
def test_missing_or_empty_api_key_is_rejected(
    value: str | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    if value is None:
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    else:
        monkeypatch.setenv("OPENAI_API_KEY", value)

    with pytest.raises(ValidationError):
        Settings()
