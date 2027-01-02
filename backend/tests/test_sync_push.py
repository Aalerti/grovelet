import sqlite3
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

from grovelet.events import list_events
from grovelet.reminders import list_reminders
from grovelet.sync.log import last_seq, read_epoch

URL = "/api/v1/sync/operations"
EVENT = {"title": "Врач", "starts_at": "2026-12-06T12:00:00Z"}
REMINDER = {"text": "Дуб", "due_at": "2026-12-06T12:00:00Z"}


def operation(entity: str, id_: str, data: Any, **extra: Any) -> dict[str, Any]:
    action = "delete" if data is None else "put"
    return {
        "op_id": str(uuid4()),
        "entity": entity,
        "id": id_,
        "action": action,
        "data": data,
        **extra,
    }


def push(
    client: TestClient, conn: sqlite3.Connection, *operations: dict[str, Any]
) -> list[dict[str, Any]]:
    body = {"epoch": read_epoch(conn), "operations": operations}
    response = client.post(URL, json=body)
    assert response.status_code == 200, response.text
    results: list[dict[str, Any]] = response.json()
    assert [r["op_id"] for r in results] == [item["op_id"] for item in operations]
    return results


def test_create_change_and_delete(client: TestClient, conn: sqlite3.Connection) -> None:
    created = push(
        client,
        conn,
        operation("event", "e", EVENT),
        operation("reminder", "r", REMINDER),
    )
    assert [(r["status"], r["seq"]) for r in created] == [
        ("applied", 1),
        ("applied", 2),
    ]
    assert [(event.uid, event.data.title) for event in list_events(conn)] == [
        ("e", "Врач")
    ]
    assert [item.uid for item in list_reminders(conn)] == ["r"]

    push(
        client,
        conn,
        operation("event", "e", {**EVENT, "title": "Зубной"}, base_seq=1),
        operation("reminder", "r", {**REMINDER, "done": True}, base_seq=2),
    )
    assert [event.data.title for event in list_events(conn)] == ["Зубной"]
    assert list_reminders(conn) == []

    removed = push(
        client, conn, operation("event", "e", None), operation("reminder", "r", None)
    )
    assert [r["status"] for r in removed] == ["applied", "applied"]
    assert list_events(conn) == []
    assert list_reminders(conn, include_done=True) == []


def test_lost_answer_is_repeated_not_reapplied(
    client: TestClient, conn: sqlite3.Connection
) -> None:
    first = operation("event", "e", EVENT)
    answer = push(client, conn, first)
    push(client, conn, operation("event", "e", {**EVENT, "title": "Позже"}))

    assert push(client, conn, first) == answer
    assert [event.data.title for event in list_events(conn)] == ["Позже"]


def test_last_write_wins_and_revives_a_deleted_event(
    client: TestClient, conn: sqlite3.Connection
) -> None:
    push(client, conn, operation("event", "e", EVENT))
    push(client, conn, operation("event", "e", None, base_seq=1))
    push(client, conn, operation("event", "e", {**EVENT, "title": "Мой"}, base_seq=1))

    assert [event.data.title for event in list_events(conn)] == ["Мой"]


def test_bad_operation_does_not_block_the_queue(
    client: TestClient, conn: sqlite3.Connection
) -> None:
    bad: list[dict[str, Any]] = [
        {},
        {"title": "x", "starts_at": "2026-12-06T12:00:00"},
        {**EVENT, "title": " "},
        {**EVENT, "ends_at": "2026-12-06T11:00:00Z"},
        {**EVENT, "starts_at": "0001-01-01T00:00:00+03:00"},
    ]
    operations = [operation("event", f"bad{i}", data) for i, data in enumerate(bad)]
    operations.append({**operation("reminder", "no data", None), "action": "put"})

    *rejected, good = push(client, conn, *operations, operation("event", "good", EVENT))

    assert {r["status"] for r in rejected} == {"rejected"}
    assert all(r["error"] and r["seq"] is None for r in rejected)
    assert good["status"] == "applied"
    assert [event.uid for event in list_events(conn)] == ["good"]


def test_repeating_the_same_content_changes_nothing(
    client: TestClient, conn: sqlite3.Connection
) -> None:
    push(client, conn, operation("event", "e", EVENT), operation("event", "x", None))
    push(client, conn, operation("event", "e", EVENT))
    assert last_seq(conn) == 1


def test_malformed_batches_are_refused_whole(
    client: TestClient, conn: sqlite3.Connection
) -> None:
    epoch = read_epoch(conn)
    twice = [operation("event", "e", EVENT), operation("event", "e", None)]
    cases = [
        ({"epoch": epoch, "operations": twice}, 422),
        ({"epoch": epoch, "operations": [operation("attachment", "a", {})]}, 422),
        ({"epoch": "other", "operations": [operation("event", "e", EVENT)]}, 410),
    ]
    for body, status in cases:
        assert client.post(URL, json=body).status_code == status
    assert list_events(conn) == []
