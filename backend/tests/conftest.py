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
from grovelet.vault import Vault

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
        # The clock starts at 13:00: daily messages stay out of unrelated tests.
        summary_time=time(23, 59),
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
