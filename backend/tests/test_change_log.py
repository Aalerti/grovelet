import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi.testclient import TestClient

from grovelet import db
from grovelet.config import Settings
from grovelet.db import connect, init_db
from grovelet.main import create_app
from grovelet.sync.log import changes_after, read_epoch
from grovelet.vault import Vault

EVENT = {"title": "Врач", "starts_at": "2026-12-06T15:00:00+03:00"}
REMINDER = {"text": "Дуб", "due_at": "2026-12-06T15:00:00+03:00"}


class Log:
    """Reads only what has been added since the previous look."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._cursor = 0

    def news(self) -> list[tuple[str, str, bool]]:
        changes = changes_after(self._conn, self._cursor, 100)
        if changes:
            self._cursor = changes[-1].seq
        return [(change.entity, change.id, change.deleted) for change in changes]


def test_every_write_is_logged(client: TestClient, conn: sqlite3.Connection) -> None:
    log = Log(conn)
    for url, body, entity in (
        ("/api/v1/events", EVENT, "event"),
        ("/api/v1/reminders", REMINDER, "reminder"),
    ):
        created = client.post(url, json=body).json()
        uid = created["uid"]
        assert log.news() == [(entity, uid, False)]
        client.put(f"{url}/{created['id']}", json=body)
        assert log.news() == [(entity, uid, False)]
        client.delete(f"{url}/{created['id']}")
        assert log.news() == [(entity, uid, True)]

    client.post("/api/v1/attachments", params={"name": "a"}, content=b"x")
    client.post("/api/v1/attachments", params={"name": "b"}, content=b"x")
    assert [(entity, gone) for entity, _, gone in log.news()] == [("attachment", False)]


def test_note_changes_are_logged(client: TestClient, conn: sqlite3.Connection) -> None:
    log = Log(conn)
    note = client.put("/api/v1/notes/a.md", json={"content": "раз"}).json()
    assert log.news() == [("note", "a.md", False)]

    client.post("/api/v1/note-moves", json={"source": "a.md", "target": "b.md"})
    assert log.news() == [("note", "a.md", True), ("note", "b.md", False)]

    client.delete("/api/v1/notes/b.md", params={"base_hash": note["content_hash"]})
    assert log.news() == [("note", "b.md", True)]


def test_log_keeps_one_entry_per_entity_and_never_reuses_numbers(
    client: TestClient, conn: sqlite3.Connection
) -> None:
    client.post("/api/v1/daily/2026-12-05")
    event = client.post("/api/v1/events", json=EVENT).json()
    for _ in range(3):
        client.put(f"/api/v1/events/{event['id']}", json=EVENT)

    changes = changes_after(conn, 0, 100)

    assert [(change.seq, change.entity) for change in changes] == [
        (1, "note"),
        (5, "event"),
    ]


def test_edits_on_disk_are_found_at_startup(settings: Settings, vault: Vault) -> None:
    for name in ("same", "edited", "removed"):
        vault.write_note(f"{name}.md", name)
    with TestClient(create_app(settings)):
        pass
    with closing(connect(settings.db_path)) as conn:
        log = Log(conn)
        assert len(log.news()) == 3
        epoch = read_epoch(conn)

        vault.write_note("edited.md", "новый текст", overwrite=True)
        vault.write_note("new.md", "new")
        vault.delete_note("removed.md")
        with TestClient(create_app(settings)):
            pass

        assert log.news() == [
            ("note", "edited.md", False),
            ("note", "new.md", False),
            ("note", "removed.md", True),
        ]
        assert read_epoch(conn) == epoch


def test_existing_data_enters_the_log_on_upgrade(tmp_path: Path) -> None:
    before = next(i for i, sql in enumerate(db.MIGRATIONS) if "TABLE changes" in sql)
    with closing(connect(tmp_path / "old.db")) as conn:
        for number, script in enumerate(db.MIGRATIONS[:before], start=1):
            conn.executescript(f"{script}; PRAGMA user_version = {number};")
        conn.execute(
            "INSERT INTO events (uid, title, starts_at, created_at, updated_at, "
            "deleted) VALUES ('old', 'x', '', '', '', 1)"
        )
        conn.commit()

        init_db(conn)

        assert Log(conn).news() == [("event", "old", True)]
