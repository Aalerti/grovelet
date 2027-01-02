"""Synchronization endpoints; the contract is docs/adr/ADR-0002."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel

from grovelet.api.deps import ConnDep, ServicesDep
from grovelet.db import transaction
from grovelet.sync.pull import ResyncRequired, pull

router = APIRouter(prefix="/sync", tags=["sync"])


class ChangeOut(BaseModel):
    seq: int
    entity: Literal["event", "reminder", "note", "attachment"]
    id: str
    deleted: bool
    data: dict[str, Any] | None


class PageOut(BaseModel):
    epoch: str
    changes: list[ChangeOut]
    cursor: int
    has_more: bool


@contextmanager
def resync_errors() -> Iterator[None]:
    try:
        yield
    except ResyncRequired as exc:
        raise HTTPException(status.HTTP_410_GONE, str(exc)) from exc


@router.get("/changes")
def read_changes(
    services: ServicesDep,
    conn: ConnDep,
    epoch: Annotated[str | None, Query()] = None,
    cursor: Annotated[int, Query(ge=0, lt=2**63)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> PageOut:
    """Changes after the cursor. Answers 410 when the client must start over."""
    with resync_errors(), transaction(conn):
        page = pull(conn, services.vault, epoch=epoch, cursor=cursor, limit=limit)
    return PageOut(
        epoch=page.epoch,
        changes=[ChangeOut(**vars(change)) for change in page.changes],
        cursor=page.cursor,
        has_more=page.has_more,
    )
