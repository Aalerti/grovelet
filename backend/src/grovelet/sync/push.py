"""Apply the edits that a client made offline (ADR-0002, sections 4 and 5)."""

import json
import sqlite3
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from grovelet.db import transaction
from grovelet.events import delete_event, get_event_by_uid, put_event
from grovelet.reminders import delete_reminder, get_reminder_by_uid, put_reminder
from grovelet.schemas import EventBody, NoteText, ReminderBody
from grovelet.sync.log import Entity, find_change
from grovelet.sync.note_push import push_note, push_note_deletion
from grovelet.vault import Vault, VaultError


@dataclass(frozen=True)
class Operation:
    op_id: str
    entity: Entity
    id: str
    action: Literal["put", "delete"]
    base_seq: int | None
    data: dict[str, Any] | None


@dataclass(frozen=True)
class Result:
    status: Literal["applied", "kept", "rejected"]
    seq: int | None = None
    conflict_copy: str | None = None
    error: str | None = None


def apply_operation(
    conn: sqlite3.Connection,
    vault: Vault,
    operation: Operation,
    now: datetime,
    home: ZoneInfo,
) -> Result:
    """Apply once. The effect and the remembered answer commit together."""
    with transaction(conn):
        known = conn.execute(
            "SELECT result FROM sync_operations WHERE op_id = ?", (operation.op_id,)
        ).fetchone()
        if known is not None:
            return Result(**json.loads(known[0]))
        try:
            if operation.entity == "note":
                result = _apply_to_note(conn, vault, operation, now, home)
            else:
                _apply(conn, operation, now)
                result = Result("applied")
        except ValidationError as exc:
            result = Result("rejected", error=_first_problem(exc))
        except (ValueError, VaultError) as exc:
            result = Result("rejected", error=str(exc))
        else:
            change = find_change(conn, operation.entity, operation.id)
            if change is not None:
                result = replace(result, seq=change.seq)
        conn.execute(
            "INSERT INTO sync_operations (op_id, result) VALUES (?, ?)",
            (operation.op_id, json.dumps(asdict(result))),
        )
        return result


def _apply(conn: sqlite3.Connection, operation: Operation, now: datetime) -> None:
    """Last write wins. Input is validated before anything is written."""
    if operation.entity == "event":
        if operation.action == "put":
            event_data = EventBody.model_validate(operation.data).to_input()
            put_event(conn, operation.id, event_data, now)
        elif (event := get_event_by_uid(conn, operation.id)) is not None:
            delete_event(conn, event.id, now)
    elif operation.entity == "reminder":
        if operation.action == "put":
            reminder_data = ReminderBody.model_validate(operation.data).to_input()
            put_reminder(conn, operation.id, reminder_data, now)
        elif (reminder := get_reminder_by_uid(conn, operation.id)) is not None:
            delete_reminder(conn, reminder.id, now)
    else:
        raise ValueError(f"{operation.entity} cannot be changed through sync")


def _apply_to_note(
    conn: sqlite3.Connection,
    vault: Vault,
    operation: Operation,
    now: datetime,
    home: ZoneInfo,
) -> Result:
    if operation.action == "delete":
        deleted = push_note_deletion(
            conn, vault, operation.id, base_seq=operation.base_seq
        )
        return Result("applied" if deleted else "kept")
    copy = push_note(
        conn,
        vault,
        operation.id,
        NoteText.model_validate(operation.data).content,
        base_seq=operation.base_seq,
        now=now,
        home=home,
    )
    return Result("applied", conflict_copy=copy)


def _first_problem(exc: ValidationError) -> str:
    problem = exc.errors()[0]
    where = ".".join(str(part) for part in problem["loc"])
    return f"{where}: {problem['msg']}" if where else str(problem["msg"])
