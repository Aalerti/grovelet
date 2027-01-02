"""Where notifications go. Every device is switched on and off by hand (B6)."""

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from grovelet.events import utc_text

# The bot is a single built-in device; clients register the other kinds.
ClientKind = Literal["android", "desktop"]


@dataclass(frozen=True)
class Device:
    id: int
    name: str
    kind: str
    enabled: bool


def _from_row(row: sqlite3.Row) -> Device:
    return Device(
        int(row["id"]), str(row["name"]), str(row["kind"]), bool(row["enabled"])
    )


def register_device(
    conn: sqlite3.Connection, name: str, kind: ClientKind, now: datetime
) -> Device:
    row = conn.execute(
        "INSERT INTO devices (name, kind, created_at) VALUES (?, ?, ?) RETURNING *",
        (name, kind, utc_text(now)),
    ).fetchone()
    return _from_row(row)


def list_devices(conn: sqlite3.Connection) -> list[Device]:
    rows = conn.execute("SELECT * FROM devices ORDER BY id")
    return [_from_row(row) for row in rows]


def update_device(
    conn: sqlite3.Connection, device_id: int, name: str, enabled: bool
) -> Device | None:
    row = conn.execute(
        "UPDATE devices SET name = ?, enabled = ? WHERE id = ? RETURNING *",
        (name, enabled, device_id),
    ).fetchone()
    return None if row is None else _from_row(row)


def delete_device(conn: sqlite3.Connection, device_id: int) -> bool:
    """Forget a client device. The built-in bot can only be switched off."""
    cursor = conn.execute(
        "DELETE FROM devices WHERE id = ? AND kind <> 'telegram'", (device_id,)
    )
    return cursor.rowcount == 1
