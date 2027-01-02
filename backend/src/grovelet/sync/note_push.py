"""Offline edits of notes: nothing that was written is ever lost (ADR-0002, 5)."""

import sqlite3
from datetime import datetime
from pathlib import PurePosixPath
from zoneinfo import ZoneInfo

from grovelet.db import content_hash
from grovelet.notes import delete_note, save_note
from grovelet.sync.log import find_change, log_note
from grovelet.vault import MAX_NAME_BYTES, Vault


def push_note(
    conn: sqlite3.Connection,
    vault: Vault,
    path: str,
    content: str,
    *,
    base_seq: int | None,
    now: datetime,
    home: ZoneInfo,
) -> str | None:
    """Write the client's text. Returns the path of a conflict copy, if any."""
    if not vault.has_note(path):
        # New, or deleted elsewhere in the meantime: an edit beats a deletion.
        save_note(conn, vault, path, content, base_hash=None)
        return None
    current = vault.read_note(path)
    if current == content:
        return None
    copy = None
    if _changed_since(conn, path, current, base_seq):
        copy = _copy_path(vault, path, now.astimezone(home))
        save_note(conn, vault, copy, current, base_hash=None)
    save_note(conn, vault, path, content, base_hash=content_hash(current))
    return copy


def push_note_deletion(
    conn: sqlite3.Connection, vault: Vault, path: str, *, base_seq: int | None
) -> bool:
    """Delete the version the client saw. False: a newer one was kept."""
    if not vault.has_note(path):
        return True
    current = vault.read_note(path)
    if _changed_since(conn, path, current, base_seq):
        # A new number makes the next pull bring the note back to the client,
        # even if its cursor is already past the edit.
        log_note(conn, path, content_hash(current))
        return False
    delete_note(conn, vault, path, base_hash=content_hash(current))
    return True


def _changed_since(
    conn: sqlite3.Connection, path: str, current: str, base_seq: int | None
) -> bool:
    change = find_change(conn, "note", path)
    return (
        change is None
        or change.seq != base_seq
        # Edited on the server's disk and not logged yet.
        or change.content_hash != content_hash(current)
    )


def _copy_path(vault: Vault, path: str, moment: datetime) -> str:
    note = PurePosixPath(path)
    number = 1
    while True:
        extra = f" {number}" if number > 1 else ""
        suffix = f" (конфликт {moment:%Y-%m-%d %H-%M-%S}{extra}).md"
        room = MAX_NAME_BYTES - len(suffix.encode())
        stem = note.stem.encode()[:room].decode("utf-8", "ignore")
        copy = str(note.with_name(stem + suffix))
        if not vault.has_note(copy):
            return copy
        number += 1
