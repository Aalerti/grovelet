"""Application settings, loaded from GROVELET_* environment variables or .env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="GROVELET_", env_file=".env", extra="ignore"
    )

    vault_dir: Path = Path("data/vault")
    db_path: Path = Path("data/grovelet.db")
    home_timezone: str = "Europe/Moscow"
    # Empty token is dev-only; the auth PR (stage 1) rejects it in production.
    api_token: str = ""
    http_proxy: str | None = None
    no_proxy: str = "127.0.0.1,localhost"


def load_settings() -> Settings:
    return Settings()
