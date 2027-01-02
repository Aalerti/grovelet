"""Shared fixtures: a real app over a temporary vault and database."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime, time, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from grovelet.config import Settings
from grovelet.db import connect, init_db
from grovelet.main import create_app
from grovelet.scheduler import Heartbeat
from grovelet.telegram.channel import TelegramChannel
from grovelet.telegram.poller import Poller
from grovelet.vault import Vault
from tests.telegram_fake import OWNER, FakeTelegram

TOKEN = "test-token"


class FakeClock:
    """Time that moves only when a test moves it."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, delta: timedelta) -> None:
        self.now += delta


@pytest.fixture
def clock() -> FakeClock:
    # Saturday, 13:00 in Moscow.
    return FakeClock(datetime(2026, 12, 5, 10, tzinfo=UTC))


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.chdir(tmp_path)  # keep a developer's .env out of the tests
    return Settings(
        vault_dir=tmp_path / "vault",
        db_path=tmp_path / "grovelet.db",
        home_timezone="Europe/Moscow",
        api_token=TOKEN,
        scheduler_enabled=False,
        telegram_chat_id=OWNER,
        # The clock starts at 13:00: daily messages stay out of unrelated tests.
        summary_time=time(23, 59),
        morning_plan_time=time(23, 59),
        evening_review_time=time(23, 59),
    )


@pytest.fixture
def client(settings: Settings, clock: FakeClock) -> Iterator[TestClient]:
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(create_app(settings, clock), headers=headers) as test_client:
        yield test_client


@pytest.fixture
def vault(settings: Settings) -> Vault:
    return Vault(settings.vault_dir)


@pytest.fixture
def conn(settings: Settings) -> Iterator[sqlite3.Connection]:
    with closing(connect(settings.db_path)) as connection:
        init_db(connection)
        yield connection


@pytest.fixture
def telegram() -> FakeTelegram:
    return FakeTelegram()


@pytest.fixture
def poller(
    settings: Settings,
    conn: sqlite3.Connection,  # creates the schema
    vault: Vault,
    telegram: FakeTelegram,
    clock: FakeClock,
) -> Poller:
    return Poller(settings, vault, telegram.client, clock)


@pytest.fixture
def telegram_heartbeat(
    settings: Settings,
    conn: sqlite3.Connection,
    telegram: FakeTelegram,
    clock: FakeClock,
) -> Heartbeat:
    """A tick that delivers to the fake Telegram."""
    channel = TelegramChannel(telegram.client, OWNER)
    return Heartbeat(settings, {"telegram": channel}, clock)
