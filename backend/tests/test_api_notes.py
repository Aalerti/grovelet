import sqlite3

from fastapi.testclient import TestClient

from grovelet.db import search_notes
from grovelet.vault import Vault

URL = "/api/v1/notes"


def found(conn: sqlite3.Connection, query: str) -> list[str]:
    return [hit.path for hit in search_notes(conn, query)]


def test_create_read_replace_delete(
    client: TestClient, vault: Vault, conn: sqlite3.Connection
) -> None:
    created = client.put(f"{URL}/идеи/роща.md", json={"content": "# Роща\n\nдуб"})
    assert created.status_code == 201
    first = created.json()
    assert first["title"] == "Роща"
    assert client.get(f"{URL}/идеи/роща.md").json() == first
    assert found(conn, "дуб") == ["идеи/роща.md"]

    replaced = client.put(
        f"{URL}/идеи/роща.md",
        json={"content": "клён", "base_hash": first["content_hash"]},
    )
    assert replaced.status_code == 200
    assert vault.read_note("идеи/роща.md") == "клён"
    assert found(conn, "дуб") == []
    assert [note["path"] for note in client.get(URL).json()] == ["идеи/роща.md"]

    current = {"base_hash": replaced.json()["content_hash"]}
    assert client.delete(f"{URL}/идеи/роща.md", params=current).status_code == 204
    assert client.get(f"{URL}/идеи/роща.md").status_code == 404
    assert client.get(URL).json() == []
    assert found(conn, "клён") == []


def test_nobody_overwrites_a_version_they_have_not_seen(
    client: TestClient, vault: Vault
) -> None:
    client.put(f"{URL}/a.md", json={"content": "первая"})

    again = client.put(f"{URL}/a.md", json={"content": "вторая"})
    stale = client.put(f"{URL}/a.md", json={"content": "x", "base_hash": "0" * 64})
    removed = client.delete(f"{URL}/a.md", params={"base_hash": "0" * 64})

    assert [r.status_code for r in (again, stale, removed)] == [409, 409, 409]
    assert client.delete(f"{URL}/a.md").status_code == 422  # base_hash is required
    assert vault.read_note("a.md") == "первая"


def test_line_endings_survive_and_keep_the_hash_valid(client: TestClient) -> None:
    created = client.put(f"{URL}/a.md", json={"content": "раз\r\nдва\r\n"}).json()

    read = client.get(f"{URL}/a.md").json()

    assert read["content"] == "раз\r\nдва\r\n"
    assert read["content_hash"] == created["content_hash"]


def test_move_keeps_content_and_refuses_to_replace(client: TestClient) -> None:
    client.put(f"{URL}/a.md", json={"content": "текст"})
    client.put(f"{URL}/b.md", json={"content": "другой"})

    busy = client.post("/api/v1/note-moves", json={"source": "a.md", "target": "b.md"})
    moved = client.post(
        "/api/v1/note-moves", json={"source": "a.md", "target": "архив/a.md"}
    )
    missing = client.post(
        "/api/v1/note-moves", json={"source": "a.md", "target": "c.md"}
    )

    assert busy.status_code == 409
    assert moved.status_code == 200
    assert moved.json()["content"] == "текст"
    assert missing.status_code == 404
    assert [n["path"] for n in client.get(URL).json()] == ["b.md", "архив/a.md"]


def test_unsafe_or_ambiguous_paths_are_rejected(client: TestClient) -> None:
    client.put(f"{URL}/a.md", json={"content": "x"})
    bad_targets = [
        "../evil.md",
        "/etc/evil.md",
        "x//y.md",
        "./y.md",
        "x/../y.md",
        ".attachments/y.md",
        "note.txt",
        "a.md/child.md",  # the parent is a note
        "что?.md",
        "con\\y.md",
        "nul\0.md",
        "ё" * 200 + ".md",
    ]
    for target in bad_targets:
        body = {"source": "a.md", "target": target}
        response = client.post("/api/v1/note-moves", json=body)
        assert response.status_code == 422, target

    assert [note["path"] for note in client.get(URL).json()] == ["a.md"]
