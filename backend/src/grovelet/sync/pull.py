"""Give a client everything that changed after its cursor."""

import sqlite3
from dataclasses import dataclass
from typing import Any

from grovelet.attachments import describe
from grovelet.events import get_event_by_uid, utc_text
from grovelet.notes import get_note
from grovelet.reminders import get_reminder_by_uid
from grovelet.sync.log import Change, changes_after, last_seq, read_epoch
from grovelet.vault import NoteNotFound, Vault

# Notes are sent whole, so a page is limited by size as well as by count.
PAGE_CHARS = 2_000_000


class ResyncRequired(Exception):
    """The client's position means nothing here; it must start from zero."""


@dataclass(frozen=True)
class ChangeView:
    seq: int
    entity: str
    id: str
    deleted: bool
    data: dict[str, Any] | None


@dataclass(frozen=True)
class Page:
    epoch: str
    changes: list[ChangeView]
    cursor: int
    has_more: bool


def check_epoch(conn: sqlite3.Connection, epoch: str | None) -> str:
    current = read_epoch(conn)
    if epoch is not None and epoch != current:
        raise ResyncRequired("the server database was replaced")
    return current


def pull(
    conn: sqlite3.Connection,
    vault: Vault,
    *,
    epoch: str | None,
    cursor: int,
    limit: int,
) -> Page:
    """Read one page. The caller's transaction keeps log and files consistent."""
    current_epoch = check_epoch(conn, epoch)
    if cursor > last_seq(conn):
        raise ResyncRequired("the cursor is ahead of the server")
    views: list[ChangeView] = []
    chars = 0
    # One extra row tells whether there is a next page.
    changes = changes_after(conn, cursor, limit + 1)
    taken = 0
    for change in changes[:limit]:
        if chars >= PAGE_CHARS:
            break
        data = None if change.deleted else snapshot(conn, vault, change)
        taken += 1
        cursor = change.seq
        if data is None and not change.deleted:
            # The file vanished behind our back; the next start logs its deletion.
            continue
        if change.entity == "note" and data is not None:
            chars += len(data["content"])
        views.append(
            ChangeView(change.seq, change.entity, change.id, change.deleted, data)
        )
    return Page(current_epoch, views, cursor, has_more=taken < len(changes))


def snapshot(
    conn: sqlite3.Connection, vault: Vault, change: Change
) -> dict[str, Any] | None:
    """The current content of an entity, in the same form as clients send it."""
    if change.entity == "note":
        try:
            note = get_note(vault, change.id)
        except (NoteNotFound, UnicodeDecodeError):
            return None
        return {"content": note.content}
    if change.entity == "event":
        event = get_event_by_uid(conn, change.id)
        if event is None:
            return None
        end = event.data.ends_at
        return {
            "title": event.data.title,
            "starts_at": utc_text(event.data.starts_at),
            "ends_at": utc_text(end) if end is not None else None,
            "remind_minutes": event.data.remind_minutes,
            "done": event.data.done,
        }
    if change.entity == "reminder":
        reminder = get_reminder_by_uid(conn, change.id)
        if reminder is None:
            return None
        return {
            "text": reminder.data.text,
            "due_at": utc_text(reminder.data.due_at),
            "done": reminder.data.done,
        }
    attachment = describe(conn, change.id)
    if attachment is None:
        return None
    return {
        "name": attachment.name,
        "media_type": attachment.media_type,
        "size": attachment.size,
    }
