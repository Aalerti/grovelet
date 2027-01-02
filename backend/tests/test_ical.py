from datetime import UTC, datetime, timedelta, timezone

import pytest

from grovelet.events import Event, EventInput
from grovelet.ical import export_calendar

NOW = datetime(2026, 12, 6, 10, tzinfo=UTC)


def test_exports_utc_stable_uid_and_escaped_title() -> None:
    start = NOW.astimezone(timezone(timedelta(hours=4)))
    end = start + timedelta(hours=1)
    event = Event(
        7, EventInput("План; звонок, путь\\тест\nитог", start, end), 2, NOW, NOW
    )
    result = export_calendar([event], uid_namespace="example.test").decode("utf-8")

    assert result.startswith("BEGIN:VCALENDAR\r\n")
    assert result.endswith("END:VCALENDAR\r\n")
    assert "UID:7@example.test\r\n" in result
    assert "DTSTAMP:20261206T100000Z\r\n" in result
    assert "DTSTART:20261206T100000Z\r\n" in result
    assert "DTEND:20261206T110000Z\r\n" in result
    assert "SUMMARY:План\\; звонок\\, путь\\\\тест\\nитог\r\n" in result


def test_utf8_lines_fold_without_losing_text() -> None:
    title = "Роща" * 50
    event = Event(1, EventInput(title, NOW), 1, NOW, NOW)
    result = export_calendar([event], uid_namespace="test")
    assert all(len(line) <= 75 for line in result.split(b"\r\n"))
    assert f"SUMMARY:{title}\r\n" in result.decode().replace("\r\n ", "")
    assert b"DTEND:" not in result


def test_namespaces_cannot_contain_line_breaks() -> None:
    with pytest.raises(ValueError, match="namespace"):
        export_calendar([], uid_namespace="test\r\n")
