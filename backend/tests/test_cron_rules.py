from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from grovelet.cron_rules import CronSchedule

URL = "/api/v1/cron-rules"
SUNDAY = datetime(2026, 11, 29, tzinfo=UTC)


def weekdays(field: str) -> str:
    """Days of one week, starting on Sunday, on which the rule runs."""
    schedule = CronSchedule(f"0 12 * * {field}", ZoneInfo("UTC"))
    names: list[str] = []
    moment = SUNDAY
    while True:
        found = schedule.next_after(moment)
        assert found is not None
        if found >= SUNDAY + timedelta(days=7):
            return " ".join(names)
        names.append(found.strftime("%a"))
        moment = found


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("0", "Sun"),
        ("1", "Mon"),
        ("7", "Sun"),
        ("mon", "Mon"),
        ("1-5", "Mon Tue Wed Thu Fri"),
        ("fri-mon", "Sun Mon Fri Sat"),
        ("5-7", "Sun Fri Sat"),
        ("0-7", "Sun Mon Tue Wed Thu Fri Sat"),
        ("*", "Sun Mon Tue Wed Thu Fri Sat"),
        ("*/2", "Sun Tue Thu Sat"),
        ("1-5/2", "Mon Wed Fri"),
        ("MON,3", "Mon Wed"),
    ],
)
def test_weekdays_follow_cron_numbering(field: str, expected: str) -> None:
    assert weekdays(field) == expected


def test_next_run_is_strictly_later_and_in_home_time() -> None:
    schedule = CronSchedule("0 9 * * *", ZoneInfo("Europe/Moscow"))
    nine = datetime(2026, 12, 5, 6, tzinfo=UTC)

    assert schedule.next_after(nine - timedelta(seconds=1)) == nine
    assert schedule.next_after(nine) == nine + timedelta(days=1)


def test_rule_lifecycle(client: TestClient) -> None:
    body = {"text": "Обзор недели", "cron": "0  9 * * 1"}
    created = client.post(URL, json=body)
    assert created.status_code == 201
    rule = created.json()
    assert rule["cron"] == "0 9 * * 1"
    assert rule["next_run"] == "2026-12-07T06:00:00Z"  # Monday, 9:00 in Moscow

    url = f"{URL}/{rule['id']}"
    paused = client.put(url, json={**body, "enabled": False}).json()
    assert paused["next_run"] is None
    assert client.get(URL).json() == [paused]
    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404
    assert client.put(url, json=body).status_code == 404


@pytest.mark.parametrize(
    "cron",
    [
        "",
        "* * * *",
        "61 * * * *",
        "* * * * 8",
        "* * * * x",
        "* * * * */0",
        "0 0 30 2 *",
    ],
)
def test_impossible_rules_are_rejected(client: TestClient, cron: str) -> None:
    response = client.post(URL, json={"text": "x", "cron": cron})
    assert response.status_code == 422
