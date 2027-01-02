"""Calendar events over HTTP: CRUD, time windows, .ics export and import."""

from collections import Counter
from dataclasses import replace as replace_fields
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import AwareDatetime, BaseModel

from grovelet.api.deps import ConnDep, ServicesDep, input_errors
from grovelet.db import transaction
from grovelet.event_windows import events_in_window
from grovelet.events import (
    Event,
    create_event,
    delete_event,
    get_event,
    get_event_by_uid,
    list_events,
    put_event,
    update_event,
)
from grovelet.ical import export_calendar, parse_calendar
from grovelet.schemas import EventBody

router = APIRouter(tags=["events"])


class EventOut(BaseModel):
    id: int
    uid: str
    title: str
    starts_at: datetime
    ends_at: datetime | None
    remind_minutes: int
    done: bool
    version: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, event: Event) -> "EventOut":
        return cls(
            id=event.id,
            uid=event.uid,
            title=event.data.title,
            starts_at=event.data.starts_at,
            ends_at=event.data.ends_at,
            remind_minutes=event.data.remind_minutes,
            done=event.data.done,
            version=event.version,
            created_at=event.created_at,
            updated_at=event.updated_at,
        )


def found(event: Event | None) -> Event:
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
    return event


@router.post("/events", status_code=status.HTTP_201_CREATED)
def create(body: EventBody, services: ServicesDep, conn: ConnDep) -> EventOut:
    with input_errors():
        data = body.to_input()
    with transaction(conn):
        return EventOut.of(create_event(conn, data, services.clock()))


@router.get("/events")
def read_window(
    conn: ConnDep,
    start: Annotated[AwareDatetime, Query()],
    end: Annotated[AwareDatetime, Query()],
) -> list[EventOut]:
    """Events overlapping [start, end): one call for a day, a week or a list."""
    with input_errors():
        events = events_in_window(conn, start, end)
    return [EventOut.of(event) for event in events]


@router.get("/events.ics", response_class=Response)
def export_ics(conn: ConnDep) -> Response:
    return Response(
        export_calendar(list_events(conn)),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="grovelet.ics"'},
    )


class SkippedOut(BaseModel):
    title: str
    reason: str


class ImportOut(BaseModel):
    created: int
    updated: int
    unchanged: int
    skipped: list[SkippedOut]


@router.post("/events.ics")
async def import_ics(
    request: Request, services: ServicesDep, conn: ConnDep
) -> ImportOut:
    """The request body is the file. Importing it again changes nothing."""
    raw = await request.body()

    def store() -> ImportOut:
        with input_errors():
            events, skipped = parse_calendar(raw, services.settings.tz)
        results: Counter[str] = Counter()
        with transaction(conn):
            for item in events:
                data = item.data
                known = get_event_by_uid(conn, item.uid)
                if known is not None:  # the file does not carry these two
                    data = replace_fields(
                        data,
                        remind_minutes=known.data.remind_minutes,
                        done=known.data.done,
                    )
                results[put_event(conn, item.uid, data, services.clock())] += 1
        return ImportOut(
            created=results["created"],
            updated=results["updated"],
            unchanged=results["unchanged"],
            skipped=[SkippedOut(**vars(item)) for item in skipped],
        )

    return await run_in_threadpool(store)


@router.get("/events/{event_id}")
def read_one(event_id: int, conn: ConnDep) -> EventOut:
    return EventOut.of(found(get_event(conn, event_id)))


@router.put("/events/{event_id}")
def replace(
    event_id: int, body: EventBody, services: ServicesDep, conn: ConnDep
) -> EventOut:
    with input_errors():
        data = body.to_input()
    with transaction(conn):
        updated = update_event(conn, event_id, data, services.clock())
        return EventOut.of(found(updated))


@router.delete("/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(event_id: int, services: ServicesDep, conn: ConnDep) -> None:
    with transaction(conn):
        if not delete_event(conn, event_id, services.clock()):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
