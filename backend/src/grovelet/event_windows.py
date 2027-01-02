"""Time-window queries for single-instance calendar events."""

import sqlite3
from datetime import datetime

from grovelet.events import Event, event_from_row, utc_text


def events_in_window(
    conn: sqlite3.Connection, start: datetime, end: datetime
) -> list[Event]:
    """Return events overlapping [start, end), including instantaneous events."""
    start_text = utc_text(start)
    end_text = utc_text(end)
    if start_text >= end_text:
        raise ValueError("window end must follow start")

    rows = conn.execute(
        """
        SELECT id, title, starts_at, ends_at, remind_minutes, version,
               created_at, updated_at
        FROM events
        WHERE deleted = 0 AND starts_at < ?
          AND (
            (ends_at IS NULL AND starts_at >= ?)
            OR ends_at > ?
          )
        ORDER BY starts_at, id
        """,
        (end_text, start_text, start_text),
    )
    return [event_from_row(row) for row in rows]
