import sqlite3
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from grovelet.capture.parser import parse_phrase
from grovelet.events import list_events

URL = "/api/v1/capture"


def test_clear_phrase_creates_an_event_in_home_time(
    client: TestClient, conn: sqlite3.Connection
) -> None:
    response = client.post(URL, json={"text": "завтра в 15 стоматолог"})

    result = response.json()
    assert result["draft"] is None
    assert result["event"]["title"] == "стоматолог"
    assert result["event"]["starts_at"] == "2026-12-06T12:00:00Z"  # 15:00 in Moscow
    assert [event.id for event in list_events(conn)] == [result["event"]["id"]]


def test_uncertain_phrases_create_nothing(
    client: TestClient, conn: sqlite3.Connection
) -> None:
    cases = {
        "завтра стоматолог": ("стоматолог", "2026-12-06T09:00:00+03:00"),
        "пслезавтра в 15 врач": ("врач", "2026-12-07T15:00:00+03:00"),
        "завтра в 15": ("", "2026-12-06T15:00:00+03:00"),
        "купить хлеб": ("купить хлеб", None),
        "через 99999999999 часов полёт": ("через 99999999999 часов полёт", None),
        "": ("", None),
    }
    for text, (title, starts_at) in cases.items():
        result = client.post(URL, json={"text": text}).json()
        assert result["event"] is None, text
        draft = result["draft"]
        assert (draft["title"], draft["starts_at"]) == (title, starts_at), text
        assert draft["reason"], text

    assert list_events(conn) == []


def test_confirmed_draft_becomes_an_event(client: TestClient) -> None:
    draft = client.post(URL, json={"text": "завтра стоматолог"}).json()["draft"]

    body = {"title": draft["title"], "starts_at": draft["starts_at"]}
    response = client.post("/api/v1/events", json=body)

    assert response.status_code == 201
    assert response.json()["starts_at"] == "2026-12-06T06:00:00Z"


def test_relative_time_counts_elapsed_hours_over_a_clock_change() -> None:
    # Berlin moves from 02:00 to 03:00 on 2026-03-29.
    now = datetime(2026, 3, 29, 1, 30, tzinfo=ZoneInfo("Europe/Berlin"))

    result = parse_phrase("через 2 часа звонок", now)

    assert result.starts_at is not None
    elapsed = result.starts_at.astimezone(UTC) - now.astimezone(UTC)
    assert elapsed == timedelta(hours=2)


def test_preview_understands_but_saves_nothing(
    client: TestClient, conn: sqlite3.Connection
) -> None:
    url = f"{URL}/preview"

    clear = client.post(url, json={"text": "завтра в 15 стоматолог"}).json()
    vague = client.post(url, json={"text": "завтра купить билеты"}).json()
    nothing = client.post(url, json={"text": "индекс"}).json()

    assert clear == {
        "title": "стоматолог",
        "starts_at": "2026-12-06T12:00:00Z",
        "reason": "",
        "certain": True,
    }
    assert (vague["certain"], vague["title"]) == (False, "купить билеты")
    assert vague["starts_at"] == "2026-12-06T09:00:00+03:00"
    assert nothing["starts_at"] is None
    assert list_events(conn) == []
