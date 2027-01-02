"""Markdown notes over HTTP. Every change names the version it is based on."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from grovelet.api.deps import ConnDep, ServicesDep
from grovelet.db import transaction
from grovelet.notes import (
    Note,
    NoteInfo,
    StaleNote,
    delete_note,
    get_note,
    list_notes,
    move_note,
    save_note,
)
from grovelet.vault import NoteExists, NoteNotFound, VaultError

router = APIRouter(tags=["notes"])

MAX_NOTE_CHARS = 2_000_000


class NoteInfoOut(BaseModel):
    path: str
    title: str
    content_hash: str
    updated_at: datetime

    @classmethod
    def of(cls, info: NoteInfo) -> "NoteInfoOut":
        return cls(**vars(info))


class NoteOut(NoteInfoOut):
    content: str

    @classmethod
    def of_note(cls, note: Note) -> "NoteOut":
        return cls(**vars(note.info), content=note.content)


class NoteBody(BaseModel):
    content: str = Field(max_length=MAX_NOTE_CHARS)
    base_hash: str | None = None


class MoveBody(BaseModel):
    source: str
    target: str


@contextmanager
def vault_errors() -> Iterator[None]:
    """Translate storage errors to HTTP statuses in one place."""
    try:
        yield
    except NoteNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except (NoteExists, StaleNote) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except VaultError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


@router.get("/notes")
def read_list(conn: ConnDep) -> list[NoteInfoOut]:
    """All notes without text; the client builds the folder tree from paths."""
    return [NoteInfoOut.of(info) for info in list_notes(conn)]


@router.get("/notes/{path:path}")
def read_one(path: str, services: ServicesDep) -> NoteOut:
    with vault_errors():
        return NoteOut.of_note(get_note(services.vault, path))


@router.put("/notes/{path:path}")
def save(
    path: str,
    body: NoteBody,
    services: ServicesDep,
    conn: ConnDep,
    response: Response,
) -> NoteOut:
    """Create without base_hash, replace with it. A mismatch answers 409."""
    with vault_errors(), transaction(conn):
        note = save_note(
            conn, services.vault, path, body.content, base_hash=body.base_hash
        )
    if body.base_hash is None:
        response.status_code = status.HTTP_201_CREATED
    return NoteOut.of_note(note)


@router.delete("/notes/{path:path}", status_code=status.HTTP_204_NO_CONTENT)
def remove(
    path: str,
    base_hash: Annotated[str, Query()],
    services: ServicesDep,
    conn: ConnDep,
) -> None:
    with vault_errors(), transaction(conn):
        delete_note(conn, services.vault, path, base_hash=base_hash)


@router.post("/note-moves")
def move(body: MoveBody, services: ServicesDep, conn: ConnDep) -> NoteOut:
    """Rename or move a note. Wiki links in other notes are left as they are."""
    with vault_errors(), transaction(conn):
        return NoteOut.of_note(
            move_note(conn, services.vault, body.source, body.target)
        )
