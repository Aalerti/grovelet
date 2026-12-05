from pathlib import Path

import pytest

from grovelet.config import Settings, load_settings


def test_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    settings = Settings()

    assert settings.vault_dir == Path("data/vault")
    assert settings.db_path == Path("data/grovelet.db")
    assert settings.home_timezone == "Europe/Moscow"
    assert settings.api_token == ""


def test_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROVELET_VAULT_DIR", "/tmp/grovelet-vault")
    monkeypatch.setenv("GROVELET_API_TOKEN", "secret-token")

    settings = load_settings()

    assert settings.vault_dir == Path("/tmp/grovelet-vault")
    assert settings.api_token == "secret-token"


def test_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".env").write_text(
        "GROVELET_HOME_TIMEZONE=Asia/Tokyo\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)

    assert load_settings().home_timezone == "Asia/Tokyo"


def test_env_overrides_dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".env").write_text(
        "GROVELET_HOME_TIMEZONE=Asia/Tokyo\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GROVELET_HOME_TIMEZONE", "UTC")

    assert load_settings().home_timezone == "UTC"
