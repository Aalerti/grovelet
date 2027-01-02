import sqlite3
from pathlib import Path

from grovelet.db import connect, index_note, init_db, rebuild_index, search_notes
from grovelet.vault import Vault


def found(conn: sqlite3.Connection, query: str) -> list[str]:
    return [hit.path for hit in search_notes(conn, query)]


def make_db(tmp_path: Path) -> sqlite3.Connection:
    conn = connect(tmp_path / "index.db")
    init_db(conn)
    return conn


def test_schema_and_wal(tmp_path: Path) -> None:
    conn = make_db(tmp_path)

    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    assert {"notes", "links", "tags", "events"} <= tables
    mode = conn.execute("PRAGMA journal_mode").fetchone()
    assert mode is not None
    assert mode[0] == "wal"


def test_index_note_extracts_title_links_tags(tmp_path: Path) -> None:
    conn = make_db(tmp_path)

    index_note(
        conn, "a.md", "# Заголовок\n\nСсылка на [[b|другую]] и #тег #project/x\n", 1.0
    )

    assert (
        conn.execute("SELECT title FROM notes WHERE path = 'a.md'").fetchone()[0]
        == "Заголовок"
    )
    assert (
        conn.execute("SELECT dst FROM links WHERE src = 'a.md'").fetchall()[0][0] == "b"
    )
    tags = {row[0] for row in conn.execute("SELECT tag FROM tags WHERE note = 'a.md'")}
    assert tags == {"тег", "project/x"}


def test_title_falls_back_to_filename(tmp_path: Path) -> None:
    conn = make_db(tmp_path)

    index_note(conn, "inbox/idea.md", "без заголовка", 1.0)

    assert conn.execute("SELECT title FROM notes").fetchone()[0] == "idea"


def test_rebuild_index_and_search(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")
    vault.write_note("health.md", "# Здоровье\n\nЗаписаться к стоматологу.")
    vault.write_note("work.md", "# Работа\n\nСпринт и [[health|здоровье]].")
    conn = make_db(tmp_path)

    assert rebuild_index(conn, vault) == 2
    assert found(conn, "стоматолог") == ["health.md"]
    assert rebuild_index(conn, vault) == 2
    assert conn.execute("SELECT COUNT(*) FROM links").fetchone()[0] == 1


def test_reindex_replaces_old_content(tmp_path: Path) -> None:
    conn = make_db(tmp_path)
    index_note(conn, "a.md", "старое слово", 1.0)
    index_note(conn, "a.md", "новое слово", 2.0)

    assert found(conn, "старое") == []
    assert found(conn, "новое") == ["a.md"]


def test_events_schema_accepts_row(tmp_path: Path) -> None:
    conn = make_db(tmp_path)

    conn.execute(
        "INSERT INTO events (title, starts_at, created_at, updated_at) "
        "VALUES (?, ?, ?, ?)",
        (
            "Стоматолог",
            "2026-11-30T15:00:00+00:00",
            "2026-11-29T10:00:00+00:00",
            "2026-11-29T10:00:00+00:00",
        ),
    )

    row = conn.execute(
        "SELECT title, remind_minutes, version, deleted FROM events"
    ).fetchone()
    assert row[0] == "Стоматолог"
    assert row[1] == 15
    assert row[2] == 1
    assert row[3] == 0


def test_rebuild_keeps_existing_events(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")
    conn = make_db(tmp_path)
    conn.execute(
        "INSERT INTO events (title, starts_at, created_at, updated_at) "
        "VALUES (?, ?, ?, ?)",
        (
            "Встреча",
            "2026-12-05T19:00:00Z",
            "2026-12-05T10:00:00Z",
            "2026-12-05T10:00:00Z",
        ),
    )
    conn.commit()

    rebuild_index(conn, vault)

    assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
