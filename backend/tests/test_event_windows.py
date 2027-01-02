from contextlib import closing
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from grovelet.db import connect, init_db
from grovelet.event_windows import events_in_window
from grovelet.events import EventInput, create_event, delete_event

START = datetime(2026, 12, 6, 10, tzinfo=UTC)
HOUR = timedelta(hours=1)


def test_half_open_window_and_order(tmp_path: Path) -> None:
    with closing(connect(tmp_path / "calendar.db")) as conn:
        init_db(conn)
        rows = [
            EventInput("at the start", START),
            EventInput("ends at start", START - HOUR, START),
            EventInput("overlap", START - HOUR, START + HOUR),
            EventInput("same start", START),
            EventInput("at the end", START + HOUR),
            EventInput("deleted", START),
        ]
        for data in rows:
            event = create_event(conn, data, START)
        delete_event(conn, event.id, START)

        plus_four = timezone(4 * HOUR)
        end = (START + HOUR).astimezone(plus_four)
        result = events_in_window(conn, START, end)
        assert [x.data.title for x in result] == [
            "overlap",
            "at the start",
            "same start",
        ]


def test_empty_or_reversed_window_is_invalid(tmp_path: Path) -> None:
    with closing(connect(tmp_path / "calendar.db")) as conn:
        init_db(conn)
        with pytest.raises(ValueError, match="end"):
            events_in_window(conn, START, START)
        with pytest.raises(ValueError, match="timezone"):
            events_in_window(conn, START.replace(tzinfo=None), START + HOUR)
