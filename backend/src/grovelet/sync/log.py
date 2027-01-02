"""The change log: one growing counter over everything that is synchronized.

Events, reminders and attachments are logged by database triggers. Notes live
in files, so the note service logs them here.
"""

import sqlite3
from dataclasses import dataclass
from typing import Literal

Entity = Literal["event", "reminder", "note", "attachment"]


@dataclass(frozen=True)
class Change:
    seq: int
    entity: Entity
    id: str
    deleted: bool
    content_hash: str | None


_COLUMNS = "seq, entity, entity_id, deleted, content_hash"


def _from_row(row: sqlite3.Row) -> Change:
    return Change(
        seq=row["seq"],
        entity=row["entity"],
        id=row["entity_id"],
        deleted=bool(row["deleted"]),
        content_hash=row["content_hash"],
    )


def log_note(conn: sqlite3.Connection, path: str, content_hash: str | None) -> None:
    """Record the current state of a note; no hash means it was deleted."""
    conn.execute("DELETE FROM changes WHERE entity = 'note' AND entity_id = ?", (path,))
    conn.execute(
        "INSERT INTO changes (entity, entity_id, deleted, content_hash) "
        "VALUES ('note', ?, ?, ?)",
        (path, content_hash is None, content_hash),
    )


def reconcile_notes(conn: sqlite3.Connection) -> None:
    """Log notes that were changed on disk while the service was not looking.

    Call it after the index is rebuilt: the index is what is on disk, and the
    log is what the clients have been told.
    """
    changed = conn.execute(
        "SELECT n.path, n.content_hash FROM notes n "
        "LEFT JOIN changes c ON c.entity = 'note' AND c.entity_id = n.path "
        "WHERE c.content_hash IS NOT n.content_hash ORDER BY n.path"
    ).fetchall()
    vanished = conn.execute(
        "SELECT entity_id FROM changes WHERE entity = 'note' AND deleted = 0 "
        "AND entity_id NOT IN (SELECT path FROM notes) ORDER BY entity_id"
    ).fetchall()
    for row in changed:
        log_note(conn, row["path"], row["content_hash"])
    for row in vanished:
        log_note(conn, row["entity_id"], None)


def read_epoch(conn: sqlite3.Connection) -> str:
    return str(conn.execute("SELECT epoch FROM sync_state").fetchone()[0])


def last_seq(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT MAX(seq) FROM changes").fetchone()
    return int(row[0] or 0)


def find_change(
    conn: sqlite3.Connection, entity: Entity, entity_id: str
) -> Change | None:
    row = conn.execute(
        "SELECT " + _COLUMNS + " FROM changes WHERE entity = ? AND entity_id = ?",  # noqa: S608
        (entity, entity_id),
    ).fetchone()
    return None if row is None else _from_row(row)


def changes_after(conn: sqlite3.Connection, cursor: int, limit: int) -> list[Change]:
    rows = conn.execute(
        "SELECT " + _COLUMNS + " FROM changes WHERE seq > ? ORDER BY seq LIMIT ?",  # noqa: S608
        (cursor, limit),
    )
    return [_from_row(row) for row in rows]
