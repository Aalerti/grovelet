"""Serialize confirmed events as an iCalendar stream without network access."""

import re
from collections.abc import Iterable
from datetime import datetime

from grovelet.events import Event, as_utc

_NAMESPACE = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]{0,62}")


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


def export_calendar(events: Iterable[Event], *, uid_namespace: str) -> bytes:
    """Pass the same deployment-specific namespace on each export."""
    if _NAMESPACE.fullmatch(uid_namespace) is None:
        raise ValueError("invalid calendar UID namespace")

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Grovelet//Calendar//EN"]
    for event in events:
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{event.id}@{uid_namespace}",
                f"DTSTAMP:{_timestamp(event.updated_at)}",
                f"DTSTART:{_timestamp(event.data.starts_at)}",
            ]
        )
        if event.data.ends_at is not None:
            lines.append(f"DTEND:{_timestamp(event.data.ends_at)}")
        lines.extend([f"SUMMARY:{_text(event.data.title)}", "END:VEVENT"])
    lines.append("END:VCALENDAR")
    return ("\r\n".join(_fold(line) for line in lines) + "\r\n").encode("utf-8")
