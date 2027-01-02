import sqlite3
from typing import Any

import pytest
from fastapi.testclient import TestClient

from grovelet.db import search_notes
from grovelet.sync.log import find_change
from grovelet.vault import Vault
from tests.test_sync_push import operation, push

NOTE = "идеи/роща.md"
COPY = "идеи/роща (конфликт 2026-12-05 13-00-00).md"


def put(content: str, base_seq: int | None) -> dict[str, Any]:
    return operation("note", NOTE, {"content": content}, base_seq=base_seq)


@pytest.fixture
def seq(client: TestClient, conn: sqlite3.Connection) -> int:
    """The note exists, and two devices know this version of it."""
    [result] = push(client, conn, put("дуб", None))
    number: int = result["seq"]
    return number


def test_edit_of_the_latest_version_replaces_it(
    client: TestClient, conn: sqlite3.Connection, vault: Vault, seq: int
) -> None:
    [result] = push(client, conn, put("дуб и клён", seq))

    assert result["status"] == "applied"
    assert result["conflict_copy"] is None
    assert result["seq"] > seq
    assert vault.read_note(NOTE) == "дуб и клён"
    assert vault.list_notes() == [NOTE]


def test_concurrent_edits_keep_both_texts(
    client: TestClient, conn: sqlite3.Connection, vault: Vault, seq: int
) -> None:
    push(client, conn, put("с телефона", seq))
    [result] = push(client, conn, put("с ноутбука", seq))

    assert result["conflict_copy"] == COPY
    assert vault.read_note(NOTE) == "с ноутбука"
    assert vault.read_note(COPY) == "с телефона"
    assert [hit.path for hit in search_notes(conn, "телефона")] == [COPY]
    assert find_change(conn, "note", COPY) is not None  # other devices will get it

    [third] = push(client, conn, put("с планшета", seq))  # within the same second
    assert third["conflict_copy"] == COPY.replace(").md", " 2).md")


def test_same_text_is_not_a_conflict(
    client: TestClient, conn: sqlite3.Connection, vault: Vault, seq: int
) -> None:
    push(client, conn, put("одинаково", seq))
    [result] = push(client, conn, put("одинаково", seq))

    assert result["conflict_copy"] is None
    assert vault.list_notes() == [NOTE]


def test_two_devices_create_the_same_note(
    client: TestClient, conn: sqlite3.Connection, vault: Vault, seq: int
) -> None:
    [result] = push(client, conn, put("клён", None))
    assert result["conflict_copy"] == COPY
    assert vault.read_note(COPY) == "дуб"


def test_edit_beats_deletion_in_any_order(
    client: TestClient, conn: sqlite3.Connection, vault: Vault, seq: int
) -> None:
    delete = operation("note", NOTE, None, base_seq=seq)
    [edited] = push(client, conn, put("правка", seq))
    [kept] = push(client, conn, delete)
    assert kept["status"] == "kept"
    assert kept["seq"] > edited["seq"]  # so the next pull returns the note
    assert vault.read_note(NOTE) == "правка"

    [gone] = push(client, conn, operation("note", NOTE, None, base_seq=kept["seq"]))
    assert gone["status"] == "applied"
    assert vault.list_notes() == []

    [revived] = push(client, conn, put("ещё правка", kept["seq"]))
    assert revived["status"] == "applied"
    assert vault.read_note(NOTE) == "ещё правка"


def test_edit_on_the_server_disk_is_not_overwritten(
    client: TestClient, conn: sqlite3.Connection, vault: Vault, seq: int
) -> None:
    vault.write_note(NOTE, "правка в vim", overwrite=True)
    [result] = push(client, conn, put("с телефона", seq))
    assert vault.read_note(result["conflict_copy"]) == "правка в vim"


def test_long_name_still_gets_a_copy(
    client: TestClient, conn: sqlite3.Connection, vault: Vault
) -> None:
    path = "ё" * 98 + ".md"
    for content in ("раз", "два"):
        [result] = push(client, conn, operation("note", path, {"content": content}))
        assert result["status"] == "applied"
    assert vault.read_note(result["conflict_copy"]) == "раз"


def test_bad_notes_are_rejected(
    client: TestClient, conn: sqlite3.Connection, vault: Vault
) -> None:
    text = {"content": "x"}
    results = push(
        client,
        conn,
        operation("note", "../evil.md", text),
        operation("note", ".hidden/a.md", text),
        operation("note", "a.md", {}),
        operation("note", "../evil.md.md", None),
    )
    assert {r["status"] for r in results} == {"rejected"}
    assert vault.list_notes() == []
