import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from grovelet import db
from grovelet.config import Settings
from grovelet.db import init_db, transaction
from grovelet.main import create_app
from grovelet.vault import Vault


def test_startup_indexes_notes_already_on_disk(settings: Settings) -> None:
    Vault(settings.vault_dir).write_note("a.md", "# Роща")
    headers = {"Authorization": f"Bearer {settings.api_token}"}

    with TestClient(create_app(settings), headers=headers) as client:
        response = client.get("/api/v1/status")

    assert response.status_code == 200
    assert response.json()["notes"] == 1
    assert response.json()["home_timezone"] == "Europe/Moscow"


def test_private_api_requires_token_but_healthz_does_not(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/status").status_code == 401
        assert client.get("/healthz").status_code == 200


def test_broken_note_does_not_block_startup(settings: Settings) -> None:
    vault = Vault(settings.vault_dir)
    vault.write_note("good.md", "текст")
    (vault.root / "bad.md").write_bytes(b"\xff\xfe\x00")
    headers = {"Authorization": f"Bearer {settings.api_token}"}

    with TestClient(create_app(settings), headers=headers) as client:
        assert client.get("/api/v1/status").json()["notes"] == 1


def test_unknown_timezone_is_rejected_at_startup(tmp_path: Path) -> None:
    for name in ("Mars/Olympus", "", "../etc/passwd"):
        with pytest.raises(ValidationError, match="timezone"):
            Settings(home_timezone=name)


def test_migrations_run_once_and_in_order(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = len(db.MIGRATIONS)
    extra = (*db.MIGRATIONS, "CREATE TABLE extra (id INTEGER)")
    monkeypatch.setattr(db, "MIGRATIONS", extra)

    init_db(conn)
    init_db(conn)  # a second run would fail on CREATE TABLE

    assert conn.execute("PRAGMA user_version").fetchone()[0] == done + 1


def test_failed_migration_leaves_no_trace(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = len(db.MIGRATIONS)
    broken = (*db.MIGRATIONS, "CREATE TABLE half (id INTEGER); BROKEN SQL")
    monkeypatch.setattr(db, "MIGRATIONS", broken)

    with pytest.raises(sqlite3.Error):
        init_db(conn)

    assert conn.execute("PRAGMA user_version").fetchone()[0] == done
    tables = conn.execute("SELECT name FROM sqlite_master WHERE name = 'half'")
    assert tables.fetchone() is None


def test_transaction_rolls_back_on_error(conn: sqlite3.Connection) -> None:
    with pytest.raises(RuntimeError), transaction(conn):
        conn.execute("INSERT INTO tags (note, tag) VALUES ('a.md', 'x')")
        raise RuntimeError

    assert conn.execute("SELECT COUNT(*) FROM tags").fetchone()[0] == 0


def test_events_created_before_uid_existed_get_one(tmp_path: Path) -> None:
    with closing(db.connect(tmp_path / "old.db")) as conn:
        for number, script in enumerate(db.MIGRATIONS[:2], start=1):
            conn.executescript(f"{script}; PRAGMA user_version = {number};")
        for _ in range(2):
            conn.execute(
                "INSERT INTO events (title, starts_at, created_at, updated_at) "
                "VALUES ('x', '', '', '')"
            )
        conn.commit()

        init_db(conn)

        uids = [row[0] for row in conn.execute("SELECT uid FROM events")]
        assert len(set(uids)) == 2
        assert all(len(uid) == 32 for uid in uids)
