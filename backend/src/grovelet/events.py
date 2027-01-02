"""SQLite-backed calendar events. Callers own the transaction."""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime


def as_utc(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("event timestamps require an explicit timezone")
    return value.astimezone(UTC)


def utc_text(value: datetime) -> str:
    return as_utc(value).isoformat(timespec="microseconds")


@dataclass(frozen=True)
class EventInput:
    title: str
    starts_at: datetime
    ends_at: datetime | None = None
    remind_minutes: int = 15

    def __post_init__(self) -> None:
        title = self.title.strip()
        if not title:
            raise ValueError("event title is required")
        start = as_utc(self.starts_at)
        end = as_utc(self.ends_at) if self.ends_at is not None else None
        if end is not None and end <= start:
            raise ValueError("end must follow start")
        if self.remind_minutes < 0:
            raise ValueError("reminder minutes cannot be negative")
        object.__setattr__(self, "title", title)
        object.__setattr__(self, "starts_at", start)
        object.__setattr__(self, "ends_at", end)


@dataclass(frozen=True)
class Event:
    id: int
    data: EventInput
    version: int
    created_at: datetime
    updated_at: datetime


_COLUMNS = (
    "id, title, starts_at, ends_at, remind_minutes, version, created_at, updated_at"
)


def event_from_row(row: sqlite3.Row) -> Event:
    end: str | None = row["ends_at"]
    return Event(
        id=int(row["id"]),
        data=EventInput(
            title=str(row["title"]),
            starts_at=datetime.fromisoformat(row["starts_at"]),
            ends_at=datetime.fromisoformat(end) if end is not None else None,
            remind_minutes=int(row["remind_minutes"]),
        ),
        version=int(row["version"]),
        created_at=as_utc(datetime.fromisoformat(row["created_at"])),
        updated_at=as_utc(datetime.fromisoformat(row["updated_at"])),
    )


def _values(data: EventInput) -> tuple[str, str, str | None, int]:
    return (
        data.title,
        utc_text(data.starts_at),
        utc_text(data.ends_at) if data.ends_at is not None else None,
        data.remind_minutes,
    )


def create_event(conn: sqlite3.Connection, data: EventInput, now: datetime) -> Event:
    stamp = utc_text(now)
    row = conn.execute(
        "INSERT INTO events"
        "(title, starts_at, ends_at, remind_minutes, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?) RETURNING " + _COLUMNS,  # noqa: S608
        (*_values(data), stamp, stamp),
    ).fetchone()
    return event_from_row(row)


def get_event(conn: sqlite3.Connection, event_id: int) -> Event | None:
    row = conn.execute(
        "SELECT " + _COLUMNS + " FROM events WHERE id = ? AND deleted = 0",  # noqa: S608
        (event_id,),
    ).fetchone()
    return None if row is None else event_from_row(row)


def list_events(conn: sqlite3.Connection) -> list[Event]:
    rows = conn.execute(
        "SELECT "
        + _COLUMNS  # noqa: S608
        + " FROM events WHERE deleted = 0 ORDER BY starts_at, id"
    )
    return [event_from_row(row) for row in rows]


def update_event(
    conn: sqlite3.Connection, event_id: int, data: EventInput, now: datetime
) -> Event | None:
    row = conn.execute(
        "UPDATE events SET title = ?, starts_at = ?, ends_at = ?, remind_minutes = ?, "
        "updated_at = ?, version = version + 1 WHERE id = ? AND deleted = 0 RETURNING "
        + _COLUMNS,  # noqa: S608
        (*_values(data), utc_text(now), event_id),
    ).fetchone()
    return None if row is None else event_from_row(row)


def delete_event(conn: sqlite3.Connection, event_id: int, now: datetime) -> bool:
    cursor = conn.execute(
        "UPDATE events SET deleted = 1, version = version + 1, updated_at = ? "
        "WHERE id = ? AND deleted = 0",
        (utc_text(now), event_id),
    )
    return cursor.rowcount == 1
