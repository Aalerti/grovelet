"""Daily notes and notes attached to events."""

from datetime import date

from fastapi import APIRouter, HTTPException, status

from grovelet.api.deps import ConnDep, ServicesDep
from grovelet.api.events import found
from grovelet.api.notes import NoteOut, vault_errors
from grovelet.daily import ensure_daily
from grovelet.db import transaction
from grovelet.event_notes import event_note_paths, link_note, unlink_note
from grovelet.events import get_event
from grovelet.vault import NoteNotFound

router = APIRouter(tags=["daily"])


@router.post("/daily/{day}")
def open_daily(day: date, services: ServicesDep, conn: ConnDep) -> NoteOut:
    """Return the note of the day, creating it on first use."""
    with vault_errors(), transaction(conn):
        return NoteOut.of_note(ensure_daily(conn, services.vault, day))


@router.get("/events/{event_id}/notes")
def read_event_notes(event_id: int, conn: ConnDep) -> list[str]:
    found(get_event(conn, event_id))
    return event_note_paths(conn, event_id)


@router.put(
    "/events/{event_id}/notes/{path:path}", status_code=status.HTTP_204_NO_CONTENT
)
def attach_note(event_id: int, path: str, services: ServicesDep, conn: ConnDep) -> None:
    with vault_errors(), transaction(conn):
        found(get_event(conn, event_id))
        if not services.vault.has_note(path):
            raise NoteNotFound(f"note not found: {path}")
        link_note(conn, event_id, path)


@router.delete(
    "/events/{event_id}/notes/{path:path}", status_code=status.HTTP_204_NO_CONTENT
)
def detach_note(event_id: int, path: str, conn: ConnDep) -> None:
    with transaction(conn):
        if not unlink_note(conn, event_id, path):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "the note is not attached")
