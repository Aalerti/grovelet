import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from grovelet.daily import append_section, append_to_note, daily_path
from grovelet.vault import Vault

DAY = date(2026, 12, 5)


def test_section_is_created_then_extended() -> None:
    once = append_section("# 2026-12-05\n", "Итоги дня", "Посадил дуб")
    twice = append_section(once, "Итоги дня", "  Полил клён\n")

    assert once == "# 2026-12-05\n\n## Итоги дня\n\nПосадил дуб\n"
    assert twice == "# 2026-12-05\n\n## Итоги дня\n\nПосадил дуб\n\nПолил клён\n"


def test_text_lands_inside_its_section() -> None:
    content = "# День\n\n## План\n\nраз\n\n### Детали\n\nдва\n\n## Итоги\n\nтри\n"

    result = append_section(content, "План", "новое")

    assert result == (
        "# День\n\n## План\n\nраз\n\n### Детали\n\nдва\n\nновое\n\n## Итоги\n\nтри\n"
    )


def test_heading_is_plain_text_and_must_match_whole() -> None:
    result = append_section("## План (1)\n\nа\n", "План", "б")
    assert result == "## План (1)\n\nа\n\n## План\n\nб\n"
    assert append_section("", "План", "б") == "## План\n\nб\n"


def test_daily_note_is_created_once(
    client: TestClient, vault: Vault, conn: sqlite3.Connection
) -> None:
    first = client.post("/api/v1/daily/2026-12-05").json()
    assert first["path"] == "daily/2026-12-05.md"
    assert first["content"] == "# 2026-12-05\n"

    append_to_note(conn, vault, daily_path(DAY), "План", "дело")
    conn.commit()

    again = client.post("/api/v1/daily/2026-12-05").json()
    assert again["content"].endswith("## План\n\nдело\n")
    assert client.post("/api/v1/daily/2026-13-05").status_code == 422


def test_event_notes_follow_the_note(client: TestClient) -> None:
    body = {"title": "Встреча", "starts_at": "2026-12-06T15:00:00+03:00"}
    event = f"/api/v1/events/{client.post('/api/v1/events', json=body).json()['id']}"
    note = client.put("/api/v1/notes/a.md", json={"content": "протокол"}).json()

    assert client.put(f"{event}/notes/нет.md").status_code == 404
    assert client.put("/api/v1/events/999/notes/a.md").status_code == 404
    for _ in range(2):  # attaching twice is harmless
        assert client.put(f"{event}/notes/a.md").status_code == 204
    assert client.get(f"{event}/notes").json() == ["a.md"]

    client.post("/api/v1/note-moves", json={"source": "a.md", "target": "b/c.md"})
    assert client.get(f"{event}/notes").json() == ["b/c.md"]

    client.delete("/api/v1/notes/b/c.md", params={"base_hash": note["content_hash"]})
    assert client.get(f"{event}/notes").json() == []
    assert client.delete(f"{event}/notes/b/c.md").status_code == 404
