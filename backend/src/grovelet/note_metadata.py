"""Read the metadata derived from Markdown without altering the vault."""

import sqlite3


def outgoing_links(conn: sqlite3.Connection, path: str) -> list[str]:
    rows = conn.execute("SELECT dst FROM links WHERE src = ? ORDER BY dst", (path,))
    return [str(row[0]) for row in rows]


def backlinks(conn: sqlite3.Connection, target: str) -> list[str]:
    """Look up the exact indexed wiki target, without attempting alias resolution."""
    rows = conn.execute("SELECT src FROM links WHERE dst = ? ORDER BY src", (target,))
    return [str(row[0]) for row in rows]


def note_tags(conn: sqlite3.Connection, path: str) -> list[str]:
    rows = conn.execute("SELECT tag FROM tags WHERE note = ? ORDER BY tag", (path,))
    return [str(row[0]) for row in rows]


def notes_with_tag(conn: sqlite3.Connection, tag: str) -> list[str]:
    rows = conn.execute("SELECT note FROM tags WHERE tag = ? ORDER BY note", (tag,))
    return [str(row[0]) for row in rows]
