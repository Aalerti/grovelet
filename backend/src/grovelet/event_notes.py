"""Which notes belong to which event (decision F2)."""

import sqlite3


def link_note(conn: sqlite3.Connection, event_id: int, path: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO event_notes (event_id, note_path) VALUES (?, ?)",
        (event_id, path),
    )


def unlink_note(conn: sqlite3.Connection, event_id: int, path: str) -> bool:
    cursor = conn.execute(
        "DELETE FROM event_notes WHERE event_id = ? AND note_path = ?",
        (event_id, path),
    )
    return cursor.rowcount == 1


def event_note_paths(conn: sqlite3.Connection, event_id: int) -> list[str]:
    rows = conn.execute(
        "SELECT note_path FROM event_notes WHERE event_id = ? ORDER BY note_path",
        (event_id,),
    )
    return [str(row[0]) for row in rows]


def rename_note(conn: sqlite3.Connection, source: str, target: str) -> None:
    conn.execute(
        "UPDATE OR REPLACE event_notes SET note_path = ? WHERE note_path = ?",
        (target, source),
    )


def forget_note(conn: sqlite3.Connection, path: str) -> None:
    conn.execute("DELETE FROM event_notes WHERE note_path = ?", (path,))
