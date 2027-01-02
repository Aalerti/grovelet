"""iCalendar export and import (decision F1), without network access."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from icalendar import Calendar, Component

from grovelet.events import Event, EventInput, as_utc

UNTITLED = "Без названия"
MAX_UID_CHARS = 1000  # sync accepts IDs up to this length


def _text(value: str) -> str:
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _timestamp(value: datetime) -> str:
    value = as_utc(value)
    return (
        f"{value.year:04}{value.month:02}{value.day:02}"
        f"T{value.hour:02}{value.minute:02}{value.second:02}Z"
    )


def _fold(line: str) -> str:
    parts: list[str] = []
    part: list[str] = []
    size = 0
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > 75:
            parts.append("".join(part))
            part = [" "]
            size = 1
        part.append(char)
        size += width
    parts.append("".join(part))
    return "\r\n".join(parts)


def export_calendar(events: Iterable[Event]) -> bytes:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Grovelet//Calendar//EN"]
    for event in events:
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{_text(event.uid)}",
                f"DTSTAMP:{_timestamp(event.updated_at)}",
                f"DTSTART:{_timestamp(event.data.starts_at)}",
            ]
        )
        if event.data.ends_at is not None:
            lines.append(f"DTEND:{_timestamp(event.data.ends_at)}")
        lines.extend([f"SUMMARY:{_text(event.data.title)}", "END:VEVENT"])
    lines.append("END:VCALENDAR")
    return ("\r\n".join(_fold(line) for line in lines) + "\r\n").encode("utf-8")


@dataclass(frozen=True)
class ImportedEvent:
    uid: str
    data: EventInput


@dataclass(frozen=True)
class SkippedEvent:
    title: str
    reason: str


def parse_calendar(
    raw: bytes, home: ZoneInfo
) -> tuple[list[ImportedEvent], list[SkippedEvent]]:
    """Read one-off events. Anything unsupported is reported, never guessed."""
    try:
        calendar = Calendar.from_ical(raw)
    except (ValueError, IndexError, KeyError) as exc:
        raise ValueError(f"not an iCalendar file: {exc}") from exc

    events: list[ImportedEvent] = []
    skipped: list[SkippedEvent] = []
    for component in calendar.walk("VEVENT"):
        title = str(component.get("SUMMARY", "")).strip() or UNTITLED
        try:
            events.append(_read_event(component, title, home))
        except (ValueError, TypeError, AttributeError, OverflowError) as exc:
            skipped.append(SkippedEvent(title, str(exc)))
    return events, skipped


def _read_event(component: Component, title: str, home: ZoneInfo) -> ImportedEvent:
    if "RRULE" in component or "RDATE" in component or "RECURRENCE-ID" in component:
        raise ValueError("recurring events are not supported yet")
    if str(component.get("STATUS", "")).upper() == "CANCELLED":
        raise ValueError("the event is cancelled")
    uid = str(component.get("UID", "")).strip()
    if not uid:
        raise ValueError("the event has no UID")
    if len(uid) > MAX_UID_CHARS:
        raise ValueError("the event UID is too long")
    if "DTSTART" not in component:
        raise ValueError("the event has no start")

    start = _date(component, "DTSTART")
    end: date | None = None
    if "DTEND" in component:
        end = _date(component, "DTEND")
    elif "DURATION" in component:
        duration = getattr(component["DURATION"], "dt", None)
        if not isinstance(duration, timedelta):
            raise ValueError("DURATION is not a duration")
        end = start + duration
    elif not isinstance(start, datetime):
        end = start + timedelta(days=1)  # an all-day event lasts one day
    starts_at = _moment(start, home)
    ends_at = _moment(end, home) if end is not None else None
    if ends_at == starts_at:
        ends_at = None
    return ImportedEvent(uid, EventInput(title, starts_at, ends_at))


def _date(component: Component, name: str) -> date:
    """A date or a datetime, which is a subclass of date."""
    value = getattr(component[name], "dt", None)
    if not isinstance(value, date):
        raise ValueError(f"{name} is not a date")
    return value


def _moment(value: date, home: ZoneInfo) -> datetime:
    """Dates and times without a zone are meant in the owner's home timezone."""
    if not isinstance(value, datetime):
        return datetime.combine(value, time(), home)
    return value.replace(tzinfo=home) if value.tzinfo is None else value
