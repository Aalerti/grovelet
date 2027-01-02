"""Turn a phrase into a calendar event, or into a draft to confirm (C3, C4).

The one entry point for the command palette, the hotkey and the Telegram bot.
"""

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from grovelet.capture.parser import parse_phrase
from grovelet.events import Event, EventInput, create_event


@dataclass(frozen=True)
class Draft:
    """What was understood so far. starts_at is None when there was no date."""

    title: str
    starts_at: datetime | None
    reason: str


def read_phrase(text: str, now: datetime, home: ZoneInfo) -> EventInput | Draft:
    """Understand a phrase without saving anything."""
    try:
        parsed = parse_phrase(text, now.astimezone(home))
    except OverflowError:
        return Draft(" ".join(text.split()), None, "the date is out of range")
    if parsed.kind != "event" or parsed.starts_at is None:
        return Draft(parsed.title, None, parsed.reason)
    if not parsed.title:
        return Draft("", parsed.starts_at, "no title found")
    if parsed.needs_confirmation:
        return Draft(parsed.title, parsed.starts_at, parsed.reason)
    return EventInput(parsed.title, parsed.starts_at)


def capture_phrase(
    conn: sqlite3.Connection, text: str, now: datetime, home: ZoneInfo
) -> Event | Draft:
    """Save the event only when nothing had to be guessed."""
    result = read_phrase(text, now, home)
    return result if isinstance(result, Draft) else create_event(conn, result, now)
