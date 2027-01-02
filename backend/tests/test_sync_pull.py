import sqlite3
from typing import Any

import pytest
from fastapi.testclient import TestClient

from grovelet.sync import pull as pull_module
from grovelet.vault import Vault

URL = "/api/v1/sync/changes"


def pull(client: TestClient, cursor: int = 0, limit: int = 200) -> dict[str, Any]:
    response = client.get(URL, params={"cursor": cursor, "limit": limit})
    assert response.status_code == 200
    page: dict[str, Any] = response.json()
    return page


def test_first_pull_returns_everything(client: TestClient) -> None:
    event = client.post(
        "/api/v1/events",
        json={"title": "Врач", "starts_at": "2026-12-06T15:00:00+03:00"},
    ).json()
    reminder = client.post(
        "/api/v1/reminders", json={"text": "Дуб", "due_at": "2026-12-06T12:00:00Z"}
    ).json()
    client.put("/api/v1/notes/a.md", json={"content": "текст"})
    blob = client.post(
        "/api/v1/attachments",
        params={"name": "a.png"},
        content=b"x",
        headers={"Content-Type": "image/png"},
    ).json()

    page = pull(client)

    noon = "2026-12-06T12:00:00.000000+00:00"
    event_data = {
        "title": "Врач",
        "starts_at": noon,
        "ends_at": None,
        "remind_minutes": 15,
        "done": False,
    }
    blob_data = {"name": "a.png", "media_type": "image/png", "size": 1}
    live = [
        ("event", event["uid"], event_data),
        ("reminder", reminder["uid"], {"text": "Дуб", "due_at": noon, "done": False}),
        ("note", "a.md", {"content": "текст"}),
        ("attachment", blob["id"], blob_data),
    ]
    assert page["changes"] == [
        {"seq": seq, "entity": entity, "id": id_, "deleted": False, "data": data}
        for seq, (entity, id_, data) in enumerate(live, start=1)
    ]
    assert (page["cursor"], page["has_more"]) == (4, False)


def test_next_pull_returns_only_news(client: TestClient) -> None:
    note = client.put("/api/v1/notes/a.md", json={"content": "x"}).json()
    client.put("/api/v1/notes/b.md", json={"content": "x"})
    cursor = pull(client)["cursor"]
    assert pull(client, cursor)["changes"] == []

    client.delete("/api/v1/notes/a.md", params={"base_hash": note["content_hash"]})

    assert pull(client, cursor)["changes"] == [
        {"seq": 3, "entity": "note", "id": "a.md", "deleted": True, "data": None}
    ]


def read_all(client: TestClient, limit: int) -> list[list[str]]:
    pages, cursor, has_more = [], 0, True
    while has_more:
        page = pull(client, cursor, limit)
        pages.append([change["id"] for change in page["changes"]])
        cursor, has_more = page["cursor"], page["has_more"]
    return pages


def test_pages_by_count_and_by_size(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in "abcd":
        client.put(f"/api/v1/notes/{name}.md", json={"content": "x" * 10})

    assert read_all(client, 2) == [["a.md", "b.md"], ["c.md", "d.md"]]
    monkeypatch.setattr(pull_module, "PAGE_CHARS", 15)
    assert read_all(client, 3) == [["a.md", "b.md"], ["c.md", "d.md"]]
    monkeypatch.setattr(pull_module, "PAGE_CHARS", 1)  # smaller than one note
    assert read_all(client, 3) == [["a.md"], ["b.md"], ["c.md"], ["d.md"]]


def test_vanished_file_does_not_stop_the_client(
    client: TestClient, vault: Vault
) -> None:
    client.put("/api/v1/notes/a.md", json={"content": "x"})
    client.put("/api/v1/notes/b.md", json={"content": "x"})
    vault.delete_note("b.md")

    page = pull(client)

    assert [change["id"] for change in page["changes"]] == ["a.md"]
    assert (page["cursor"], page["has_more"]) == (2, False)


def test_client_of_another_database_must_start_over(
    client: TestClient, conn: sqlite3.Connection
) -> None:
    epoch = pull(client)["epoch"]

    assert client.get(URL, params={"epoch": epoch}).status_code == 200
    assert client.get(URL, params={"epoch": "other"}).status_code == 410
    assert client.get(URL, params={"epoch": epoch, "cursor": 9}).status_code == 410
