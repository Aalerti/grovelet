from datetime import timedelta

from fastapi.testclient import TestClient

from tests.conftest import FakeClock

URL = "/api/v1/events"
BODY = {"title": "Стоматолог", "starts_at": "2026-12-06T15:00:00+03:00"}


def test_event_lifecycle(client: TestClient, clock: FakeClock) -> None:
    created = client.post(URL, json=BODY)
    assert created.status_code == 201
    event = created.json()
    assert event["starts_at"] == "2026-12-06T12:00:00Z"
    assert event["remind_minutes"] == 15
    assert event["version"] == 1

    clock.advance(timedelta(hours=1))
    changed = client.put(f"{URL}/{event['id']}", json={**BODY, "title": "Врач"})
    assert changed.status_code == 200
    assert changed.json()["title"] == "Врач"
    assert changed.json()["version"] == 2
    assert changed.json()["updated_at"] == "2026-12-05T11:00:00Z"

    assert client.get(f"{URL}/{event['id']}").json() == changed.json()
    assert client.delete(f"{URL}/{event['id']}").status_code == 204
    for response in (
        client.get(f"{URL}/{event['id']}"),
        client.put(f"{URL}/{event['id']}", json=BODY),
        client.delete(f"{URL}/{event['id']}"),
    ):
        assert response.status_code == 404


def test_window_returns_only_overlapping_events(client: TestClient) -> None:
    client.post(URL, json=BODY)
    client.post(URL, json={**BODY, "starts_at": "2026-12-08T15:00:00+03:00"})

    response = client.get(
        URL,
        params={
            "start": "2026-12-06T00:00:00+03:00",
            "end": "2026-12-07T00:00:00+03:00",
        },
    )

    assert [event["starts_at"] for event in response.json()] == ["2026-12-06T12:00:00Z"]


def test_bad_input_is_a_client_error(client: TestClient) -> None:
    bad_bodies = [
        {**BODY, "title": "   "},
        {**BODY, "starts_at": "2026-12-06T15:00:00"},  # no timezone
        {**BODY, "ends_at": "2026-12-06T14:00:00+03:00"},
        {**BODY, "remind_minutes": -1},
        {**BODY, "starts_at": "0001-01-01T00:00:00+03:00"},  # not a UTC date
    ]
    for body in bad_bodies:
        assert client.post(URL, json=body).status_code == 422, body

    reversed_window = {"start": BODY["starts_at"], "end": BODY["starts_at"]}
    assert client.get(URL, params=reversed_window).status_code == 422


def test_ics_download(client: TestClient) -> None:
    client.post(URL, json=BODY)

    response = client.get("/api/v1/events.ics")

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/calendar; charset=utf-8"
    assert "SUMMARY:Стоматолог" in response.content.decode()


def test_ics_import_is_repeatable(client: TestClient) -> None:
    url = "/api/v1/events.ics"
    event = client.post(URL, json={**BODY, "remind_minutes": 60}).json()
    exported = client.get(url).content

    def upload(raw: bytes) -> list[int]:
        result = client.post(url, content=raw).json()
        return [result["created"], result["updated"], result["unchanged"]]

    assert upload(exported) == [0, 0, 1]
    assert upload(exported.replace("Стоматолог".encode(), b"Dentist")) == [0, 1, 0]
    changed = client.get(f"{URL}/{event['id']}").json()
    assert changed["title"] == "Dentist"
    assert changed["remind_minutes"] == 60

    client.delete(f"{URL}/{event['id']}")
    assert upload(exported) == [0, 1, 0]  # importing the file brings it back
    assert client.post(url, content=b"hello").status_code == 422
