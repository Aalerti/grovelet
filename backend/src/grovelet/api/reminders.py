"""Standalone reminders over HTTP."""

from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import AwareDatetime, BaseModel, Field

from grovelet.api.deps import ConnDep, ServicesDep
from grovelet.db import transaction
from grovelet.reminders import (
    Reminder,
    ReminderInput,
    create_reminder,
    delete_reminder,
    get_reminder,
    list_reminders,
    update_reminder,
)

router = APIRouter(tags=["reminders"])


class ReminderBody(BaseModel):
    text: str = Field(max_length=1000)
    due_at: AwareDatetime
    done: bool = False

    def to_input(self) -> ReminderInput:
        try:
            return ReminderInput(self.text, self.due_at, self.done)
        except (ValueError, OverflowError) as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)
            ) from exc


class ReminderOut(BaseModel):
    id: int
    uid: str
    text: str
    due_at: datetime
    done: bool
    version: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, reminder: Reminder) -> "ReminderOut":
        return cls(
            id=reminder.id,
            uid=reminder.uid,
            text=reminder.data.text,
            due_at=reminder.data.due_at,
            done=reminder.data.done,
            version=reminder.version,
            created_at=reminder.created_at,
            updated_at=reminder.updated_at,
        )


def _found(reminder: Reminder | None) -> ReminderOut:
    if reminder is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "reminder not found")
    return ReminderOut.of(reminder)


@router.post("/reminders", status_code=status.HTTP_201_CREATED)
def create(body: ReminderBody, services: ServicesDep, conn: ConnDep) -> ReminderOut:
    data = body.to_input()
    with transaction(conn):
        return ReminderOut.of(create_reminder(conn, data, services.clock()))


@router.get("/reminders")
def read_list(conn: ConnDep, include_done: bool = False) -> list[ReminderOut]:
    reminders = list_reminders(conn, include_done=include_done)
    return [ReminderOut.of(reminder) for reminder in reminders]


@router.get("/reminders/{reminder_id}")
def read_one(reminder_id: int, conn: ConnDep) -> ReminderOut:
    return _found(get_reminder(conn, reminder_id))


@router.put("/reminders/{reminder_id}")
def replace(
    reminder_id: int, body: ReminderBody, services: ServicesDep, conn: ConnDep
) -> ReminderOut:
    data = body.to_input()
    with transaction(conn):
        return _found(update_reminder(conn, reminder_id, data, services.clock()))


@router.delete("/reminders/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(reminder_id: int, services: ServicesDep, conn: ConnDep) -> None:
    with transaction(conn):
        if not delete_reminder(conn, reminder_id, services.clock()):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "reminder not found")
