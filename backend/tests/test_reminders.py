import sqlite3

from fastapi.testclient import TestClient

URL = "/api/v1/reminders"
BODY = {"text": " Полить дуб ", "due_at": "2026-12-06T09:00:00+03:00"}


def test_reminder_lifecycle(client: TestClient, conn: sqlite3.Connection) -> None:
    created = client.post(URL, json=BODY)
    assert created.status_code == 201
    reminder = created.json()
    assert reminder["text"] == "Полить дуб"
    assert reminder["due_at"] == "2026-12-06T06:00:00Z"
    assert reminder["done"] is False

    url = f"{URL}/{reminder['id']}"
    done = client.put(url, json={**BODY, "done": True}).json()
    assert done["done"] is True
    assert done["version"] == 2
    assert client.get(url).json() == done
    assert client.get(URL).json() == []
    assert client.get(URL, params={"include_done": True}).json() == [done]

    assert client.delete(url).status_code == 204
    assert client.get(URL, params={"include_done": True}).json() == []
    assert client.get(url).status_code == 404
    assert client.put(url, json=BODY).status_code == 404
    assert client.delete(url).status_code == 404
    row = conn.execute("SELECT deleted, version FROM reminders").fetchone()
    assert tuple(row) == (1, 3)  # the tombstone stays for sync


def test_list_is_ordered_by_time(client: TestClient) -> None:
    client.post(URL, json={"text": "позже", "due_at": "2026-12-06T10:00:00+03:00"})
    client.post(URL, json={"text": "раньше", "due_at": "2026-12-06T06:30:00Z"})

    assert [item["text"] for item in client.get(URL).json()] == ["раньше", "позже"]


def test_bad_reminders_are_rejected(client: TestClient) -> None:
    for change in ({"text": "  "}, {"due_at": "2026-12-06T09:00:00"}):
        assert client.post(URL, json={**BODY, **change}).status_code == 422
