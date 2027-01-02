"""Ways to find a note: full text, tags and links between notes."""

from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel

from grovelet.api.deps import ConnDep
from grovelet.db import search_notes
from grovelet.note_metadata import (
    all_tags,
    note_tags,
    notes_linking_to,
    notes_with_tag,
    outgoing_links,
)

router = APIRouter(tags=["search"])


class HitOut(BaseModel):
    path: str
    title: str
    snippet: str


class TagOut(BaseModel):
    tag: str
    notes: int


class NoteLinksOut(BaseModel):
    outgoing: list[str]
    backlinks: list[str]
    tags: list[str]


@router.get("/search")
def search(
    conn: ConnDep,
    q: Annotated[str, Query(max_length=200)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[HitOut]:
    return [HitOut(**vars(hit)) for hit in search_notes(conn, q, limit)]


@router.get("/tags")
def read_tags(conn: ConnDep) -> list[TagOut]:
    return [TagOut(tag=tag, notes=count) for tag, count in all_tags(conn)]


@router.get("/tags/{tag:path}")
def read_tagged(tag: str, conn: ConnDep) -> list[str]:
    """Paths of the notes with this tag; nested tags like work/ops are exact."""
    return notes_with_tag(conn, tag)


@router.get("/note-links/{path:path}")
def read_links(path: str, conn: ConnDep) -> NoteLinksOut:
    return NoteLinksOut(
        outgoing=outgoing_links(conn, path),
        backlinks=notes_linking_to(conn, path),
        tags=note_tags(conn, path),
    )
