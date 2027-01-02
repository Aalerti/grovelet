from contextlib import closing
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from grovelet.db import connect, init_db
from grovelet.events import (
    EventInput,
    create_event,
    delete_event,
    get_event,
    update_event,
)

NOW = datetime(2026, 12, 5, 15, tzinfo=UTC)


def test_event_input_normalizes_to_utc() -> None:
    east = timezone(timedelta(hours=4))
    data = EventInput("  Встреча  ", datetime(2026, 12, 5, 19, tzinfo=east))
    assert data.title == "Встреча"
    assert data.starts_at == NOW
    assert data.starts_at.tzinfo is UTC


def test_rejects_bad_calendar_bounds() -> None:
    with pytest.raises(ValueError, match="timezone"):
        EventInput("Встреча", NOW.replace(tzinfo=None))
    with pytest.raises(ValueError, match="end"):
        EventInput("Встреча", NOW, NOW)
    with pytest.raises(ValueError, match="reminder"):
        EventInput("Встреча", NOW, remind_minutes=-1)
    with pytest.raises(ValueError, match="title"):
        EventInput(" ", NOW)


def test_event_lifecycle_keeps_tombstone(tmp_path: Path) -> None:
    with closing(connect(tmp_path / "calendar.db")) as conn:
        init_db(conn)
        with conn:
            event = create_event(conn, EventInput("Встреча", NOW), NOW)
            assert get_event(conn, event.id) == event
            later = NOW + timedelta(hours=1)
            updated = update_event(conn, event.id, EventInput("Звонок", later), later)
            assert updated is not None
            assert updated.created_at == NOW
            assert updated.data.title == "Звонок"
            assert updated.updated_at == later
            assert updated.version == 2
            assert delete_event(conn, event.id, later)
            assert not delete_event(conn, event.id, later)
            assert get_event(conn, event.id) is None
            assert update_event(conn, event.id, updated.data, later) is None
        row = conn.execute("SELECT deleted, version FROM events").fetchone()
        assert tuple(row) == (1, 3)


def test_event_changes_are_rolled_back_by_caller(tmp_path: Path) -> None:
    with closing(connect(tmp_path / "calendar.db")) as conn:
        init_db(conn)
        event = create_event(conn, EventInput("Встреча", NOW), NOW)
        conn.rollback()
        assert get_event(conn, event.id) is None
