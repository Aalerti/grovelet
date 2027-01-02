from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from grovelet.events import Event, EventInput
from grovelet.ical import export_calendar, parse_calendar

NOW = datetime(2026, 12, 6, 10, tzinfo=UTC)


def test_exports_utc_stable_uid_and_escaped_title() -> None:
    start = NOW.astimezone(timezone(timedelta(hours=4)))
    end = start + timedelta(hours=1)
    event = Event(
        7,
        "abc@x",
        EventInput("План; звонок, путь\\тест\nитог", start, end),
        2,
        NOW,
        NOW,
    )
    result = export_calendar([event]).decode("utf-8")

    assert result.startswith("BEGIN:VCALENDAR\r\n")
    assert result.endswith("END:VCALENDAR\r\n")
    assert "UID:abc@x\r\n" in result
    assert "DTSTAMP:20261206T100000Z\r\n" in result
    assert "DTSTART:20261206T100000Z\r\n" in result
    assert "DTEND:20261206T110000Z\r\n" in result
    assert "SUMMARY:План\\; звонок\\, путь\\\\тест\\nитог\r\n" in result


def test_utf8_lines_fold_without_losing_text() -> None:
    title = "Роща" * 50
    event = Event(1, "abc", EventInput(title, NOW), 1, NOW, NOW)
    result = export_calendar([event])
    assert all(len(line) <= 75 for line in result.split(b"\r\n"))
    assert f"SUMMARY:{title}\r\n" in result.decode().replace("\r\n ", "")
    assert b"DTEND:" not in result


HOME = ZoneInfo("Europe/Moscow")


def calendar(*events: str) -> bytes:
    body = "".join(f"BEGIN:VEVENT\n{event}\nEND:VEVENT\n" for event in events)
    text = f"BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:test\n{body}END:VCALENDAR\n"
    return text.replace("\n", "\r\n").encode()


def test_own_export_reads_back_unchanged() -> None:
    data = EventInput("План; звонок, путь\\тест", NOW, NOW + timedelta(hours=1))
    raw = export_calendar([Event(1, "a,b;c", data, 1, NOW, NOW)])

    events, skipped = parse_calendar(raw, HOME)

    assert skipped == []
    assert [(event.uid, event.data) for event in events] == [("a,b;c", data)]


def test_times_are_read_in_their_own_zone() -> None:
    events, skipped = parse_calendar(
        calendar(
            "UID:utc\nDTSTART:20261206T100000Z",
            "UID:zone\nDTSTART;TZID=Europe/Berlin:20261206T100000",
            "UID:floating\nDTSTART:20261206T100000\nDURATION:PT30M",
            "UID:day\nDTSTART;VALUE=DATE:20261206",
        ),
        HOME,
    )

    assert skipped == []
    bounds = {event.uid: (event.data.starts_at, event.data.ends_at) for event in events}
    midnight = datetime(2026, 12, 5, 21, tzinfo=UTC)
    assert bounds == {
        "utc": (NOW, None),
        "zone": (NOW - timedelta(hours=1), None),
        "floating": (
            NOW - timedelta(hours=3),
            NOW - timedelta(hours=2, minutes=30),
        ),
        "day": (midnight, midnight + timedelta(days=1)),
    }


def test_unsupported_events_are_reported() -> None:
    start = "DTSTART:20261206T100000Z"
    events, skipped = parse_calendar(
        calendar(
            f"UID:1\nSUMMARY:Спорт\n{start}\nRRULE:FREQ=DAILY",
            f"UID:2\nSUMMARY:Отмена\n{start}\nSTATUS:CANCELLED",
            f"SUMMARY:Без UID\n{start}",
            "UID:4\nSUMMARY:Без начала",
            f"UID:5\nSUMMARY:Назад\n{start}\nDTEND:20261206T090000Z",
            f"UID:6\n{start}",
        ),
        HOME,
    )

    assert [event.data.title for event in events] == ["Без названия"]
    titles = ["Спорт", "Отмена", "Без UID", "Без начала", "Назад"]
    assert [item.title for item in skipped] == titles


def test_garbage_is_a_value_error() -> None:
    for raw in (b"", b"hello", b"\xff\xfe", b"BEGIN:VCALENDAR"):
        with pytest.raises(ValueError, match="iCalendar"):
            parse_calendar(raw, HOME)
