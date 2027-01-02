"""Synchronization endpoints; the contract is docs/adr/ADR-0002."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

from grovelet.api.deps import ConnDep, ServicesDep
from grovelet.db import transaction
from grovelet.sync.pull import ResyncRequired, check_epoch, pull
from grovelet.sync.push import Operation, apply_operation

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


class OperationIn(BaseModel):
    op_id: UUID
    entity: Literal["event", "reminder", "note"]
    id: str = Field(min_length=1, max_length=1000)
    action: Literal["put", "delete"]
    base_seq: int | None = None
    # Checked per operation: one bad edit must not block the rest of the queue.
    data: dict[str, Any] | None = None


class OperationsIn(BaseModel):
    epoch: str
    operations: list[OperationIn] = Field(max_length=100)

    @field_validator("operations")
    @classmethod
    def _one_per_entity(cls, value: list[OperationIn]) -> list[OperationIn]:
        # The second edit needs the seq of the first one as its base (ADR, 6.3).
        if len({(item.entity, item.id) for item in value}) != len(value):
            raise ValueError("send at most one operation per entity")
        return value


class ResultOut(BaseModel):
    op_id: UUID
    status: Literal["applied", "kept", "rejected"]
    seq: int | None
    conflict_copy: str | None
    error: str | None


@router.post("/operations")
def apply_operations(
    body: OperationsIn, services: ServicesDep, conn: ConnDep
) -> list[ResultOut]:
    """Apply queued offline edits in order, one transaction for each."""
    with resync_errors():
        check_epoch(conn, body.epoch)
    results = []
    for item in body.operations:
        operation = Operation(**{**dict(item), "op_id": item.op_id.hex})
        result = apply_operation(
            conn, services.vault, operation, services.clock(), services.settings.tz
        )
        results.append(ResultOut(op_id=item.op_id, **vars(result)))
    return results
