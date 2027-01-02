"""Note operations that keep the vault and its index in step.

Callers hold `db.transaction`, whose write lock also serializes file access.
The file changes first: if the process dies in between, the index is rebuilt
from the vault on the next start.
"""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

from grovelet.db import content_hash, index_note, note_title, unindex_note
from grovelet.event_notes import forget_note, rename_note
from grovelet.sync.log import log_note
from grovelet.vault import Vault, VaultError


class StaleNote(Exception):
    """The note changed after the caller read it."""


@dataclass(frozen=True)
class NoteInfo:
    path: str
    title: str
    content_hash: str
    updated_at: datetime


@dataclass(frozen=True)
class Note:
    info: NoteInfo
    content: str


def list_notes(conn: sqlite3.Connection) -> list[NoteInfo]:
    rows = conn.execute(
        "SELECT path, title, content_hash, mtime FROM notes ORDER BY path"
    )
    return [
        NoteInfo(
            path=str(row["path"]),
            title=str(row["title"]),
            content_hash=str(row["content_hash"]),
            updated_at=datetime.fromtimestamp(row["mtime"], UTC),
        )
        for row in rows
    ]


def get_note(vault: Vault, path: str) -> Note:
    content = vault.read_note(path)
    info = NoteInfo(
        path=path,
        title=note_title(path, content),
        content_hash=content_hash(content),
        updated_at=datetime.fromtimestamp(_mtime(vault, path), UTC),
    )
    return Note(info, content)


def save_note(
    conn: sqlite3.Connection,
    vault: Vault,
    path: str,
    content: str,
    *,
    base_hash: str | None,
) -> Note:
    """Create a note (no base_hash) or replace exactly the version it names."""
    try:
        content.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise VaultError("note text is not valid Unicode") from exc
    if base_hash is not None:
        _require_version(vault, path, base_hash)
    vault.write_note(path, content, overwrite=base_hash is not None)
    index_note(conn, path, content, _mtime(vault, path))
    log_note(conn, path, content_hash(content))
    return get_note(vault, path)


def delete_note(
    conn: sqlite3.Connection, vault: Vault, path: str, *, base_hash: str
) -> None:
    _require_version(vault, path, base_hash)
    vault.delete_note(path)
    unindex_note(conn, path)
    forget_note(conn, path)
    log_note(conn, path, None)


def move_note(conn: sqlite3.Connection, vault: Vault, source: str, target: str) -> Note:
    vault.move_note(source, target)
    unindex_note(conn, source)
    note = get_note(vault, target)
    index_note(conn, target, note.content, _mtime(vault, target))
    rename_note(conn, source, target)
    log_note(conn, source, None)
    log_note(conn, target, note.info.content_hash)
    return note


def _require_version(vault: Vault, path: str, base_hash: str) -> None:
    if content_hash(vault.read_note(path)) != base_hash:
        raise StaleNote(f"note changed since it was read: {path}")


def _mtime(vault: Vault, path: str) -> float:
    return (vault.root / path).stat().st_mtime
