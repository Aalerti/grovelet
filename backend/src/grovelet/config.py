"""Application settings, loaded from GROVELET_* environment variables or .env."""

from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="GROVELET_", env_file=".env", extra="ignore"
    )

    vault_dir: Path = Path("data/vault")
    db_path: Path = Path("data/grovelet.db")
    home_timezone: str = "Europe/Moscow"
    # When the daily messages arrive, in the home timezone.
    summary_time: time = time(8, 0)
    morning_plan_time: time = time(8, 5)
    evening_review_time: time = time(21, 0)
    # With an empty token the private API answers 503 instead of opening up.
    api_token: str = ""
    # From @BotFather. SecretStr prints as ********** in logs and tracebacks.
    telegram_token: SecretStr = SecretStr("")
    # The only person the bot talks to.
    telegram_chat_id: int | None = None
    # Off in tests and whenever a second process serves the same database.
    scheduler_enabled: bool = True
    http_proxy: str | None = None
    no_proxy: str = "127.0.0.1,localhost"

    @field_validator("home_timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (KeyError, ValueError, OSError) as exc:
            raise ValueError(f"unknown timezone: {value}") from exc
        return value

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.home_timezone)


def load_settings() -> Settings:
    return Settings()
