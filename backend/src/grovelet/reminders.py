"""Standalone reminders: a time and a text, no calendar event (decision B2).

Same conventions as events: UTC inside, tombstones, callers own the transaction.
"""

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

from grovelet.events import as_utc, utc_text


@dataclass(frozen=True)
class ReminderInput:
    text: str
    due_at: datetime
    done: bool = False

    def __post_init__(self) -> None:
        text = self.text.strip()
        if not text:
            raise ValueError("reminder text is required")
        object.__setattr__(self, "text", text)
        object.__setattr__(self, "due_at", as_utc(self.due_at))


@dataclass(frozen=True)
class Reminder:
    id: int
    uid: str
    data: ReminderInput
    version: int
    created_at: datetime
    updated_at: datetime


REMINDER_COLUMNS = "id, uid, text, due_at, done, version, created_at, updated_at"


def reminder_from_row(row: sqlite3.Row) -> Reminder:
    return Reminder(
        id=int(row["id"]),
        uid=str(row["uid"]),
        data=ReminderInput(
            text=str(row["text"]),
            due_at=datetime.fromisoformat(row["due_at"]),
            done=bool(row["done"]),
        ),
        version=int(row["version"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def create_reminder(
    conn: sqlite3.Connection, data: ReminderInput, now: datetime, uid: str | None = None
) -> Reminder:
    stamp = utc_text(now)
    row = conn.execute(
        "INSERT INTO reminders (uid, text, due_at, done, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?) RETURNING " + REMINDER_COLUMNS,  # noqa: S608
        (uid or uuid4().hex, data.text, utc_text(data.due_at), data.done, stamp, stamp),
    ).fetchone()
    return reminder_from_row(row)


def put_reminder(
    conn: sqlite3.Connection, uid: str, data: ReminderInput, now: datetime
) -> None:
    """Make the reminder with this uid look like `data`, reviving a deleted one."""
    current = get_reminder_by_uid(conn, uid)
    if current is not None and current.data == data:
        return
    cursor = conn.execute(
        "UPDATE reminders SET text = ?, due_at = ?, done = ?, updated_at = ?, "
        "version = version + 1, deleted = 0 WHERE uid = ?",
        (data.text, utc_text(data.due_at), data.done, utc_text(now), uid),
    )
    if cursor.rowcount == 0:
        create_reminder(conn, data, now, uid)


def get_reminder(conn: sqlite3.Connection, reminder_id: int) -> Reminder | None:
    row = conn.execute(
        "SELECT " + REMINDER_COLUMNS + " FROM reminders WHERE id = ? AND deleted = 0",  # noqa: S608
        (reminder_id,),
    ).fetchone()
    return None if row is None else reminder_from_row(row)


def get_reminder_by_uid(conn: sqlite3.Connection, uid: str) -> Reminder | None:
    row = conn.execute(
        "SELECT " + REMINDER_COLUMNS + " FROM reminders WHERE uid = ? AND deleted = 0",  # noqa: S608
        (uid,),
    ).fetchone()
    return None if row is None else reminder_from_row(row)


def list_reminders(
    conn: sqlite3.Connection, *, include_done: bool = False
) -> list[Reminder]:
    rows = conn.execute(
        "SELECT " + REMINDER_COLUMNS + " FROM reminders "  # noqa: S608
        "WHERE deleted = 0 AND done <= ? ORDER BY due_at, id",
        (include_done,),
    )
    return [reminder_from_row(row) for row in rows]


def update_reminder(
    conn: sqlite3.Connection, reminder_id: int, data: ReminderInput, now: datetime
) -> Reminder | None:
    row = conn.execute(
        "UPDATE reminders SET text = ?, due_at = ?, done = ?, updated_at = ?, "
        "version = version + 1 WHERE id = ? AND deleted = 0 "
        "RETURNING " + REMINDER_COLUMNS,  # noqa: S608
        (data.text, utc_text(data.due_at), data.done, utc_text(now), reminder_id),
    ).fetchone()
    return None if row is None else reminder_from_row(row)


def delete_reminder(conn: sqlite3.Connection, reminder_id: int, now: datetime) -> bool:
    cursor = conn.execute(
        "UPDATE reminders SET deleted = 1, version = version + 1, updated_at = ? "
        "WHERE id = ? AND deleted = 0",
        (utc_text(now), reminder_id),
    )
    return cursor.rowcount == 1
