"""Find what has become due and put it into the outbox.

Nothing is scheduled ahead: each run compares the database with the clock. So
a moved event needs no rescheduling, and after downtime the same query catches
up (decision B5: up to 24 hours back).
"""

import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from grovelet.buttons import ItemKind, item_buttons
from grovelet.config import Settings
from grovelet.cron_rules import CronSchedule, list_rules
from grovelet.day_summary import (
    day_bounds,
    day_summary,
    evening_question,
    morning_question,
)
from grovelet.event_windows import events_in_window
from grovelet.events import EVENT_COLUMNS, event_from_row, utc_text
from grovelet.notifications import NewNotification, enqueue, is_queued
from grovelet.reminders import REMINDER_COLUMNS, list_reminders, reminder_from_row

CATCH_UP = timedelta(hours=24)
# An event without an end is assumed to last this long.
DEFAULT_DURATION = timedelta(hours=1)


@dataclass(frozen=True)
class DailyMessage:
    """Something the owner gets once a day at a fixed local time."""

    kind: str
    at: time
    render: Callable[[sqlite3.Connection, date, ZoneInfo], str]


def daily_messages(settings: Settings) -> list[DailyMessage]:
    return [
        DailyMessage("summary", settings.summary_time, day_summary),
        DailyMessage("morning_plan", settings.morning_plan_time, morning_question),
        DailyMessage("evening_review", settings.evening_review_time, evening_question),
    ]


def collect_due(conn: sqlite3.Connection, now: datetime, settings: Settings) -> None:
    home = settings.tz
    collect_daily(conn, now, home, daily_messages(settings))
    collect_leftovers(conn, now, home, settings.evening_review_time)
    collect_events(conn, now, home)
    collect_outcomes(conn, now)
    collect_reminders(conn, now)
    collect_cron_rules(conn, now, home)


def collect_daily(
    conn: sqlite3.Connection,
    now: datetime,
    home: ZoneInfo,
    messages: Iterable[DailyMessage],
) -> None:
    """Only today's message makes sense, so it expires at midnight (B5)."""
    today = now.astimezone(home).date()
    _, midnight = day_bounds(today, home)
    for message in messages:
        due_at = datetime.combine(today, message.at, home)
        key = f"{message.kind}:{today.isoformat()}"
        if due_at > now or is_queued(conn, key):
            continue
        enqueue(
            conn,
            NewNotification(
                key=key,
                kind=message.kind,
                text=message.render(conn, today, home),
                due_at=due_at,
                expires_at=midnight,
            ),
            now,
        )


def when_text(moment: datetime, now: datetime, home: ZoneInfo) -> str:
    local = moment.astimezone(home)
    days = (local.date() - now.astimezone(home).date()).days
    day = {-1: "вчера", 0: "сегодня", 1: "завтра"}.get(days, f"{local:%d.%m}")
    return f"{day} в {local:%H:%M}"


def collect_leftovers(
    conn: sqlite3.Connection, now: datetime, home: ZoneInfo, review: time
) -> None:
    """In the evening offer to move whatever was not marked as done today."""
    today = now.astimezone(home).date()
    morning, midnight = day_bounds(today, home)
    due_at = datetime.combine(today, review, home)
    if due_at > now:
        return
    leftovers: list[tuple[ItemKind, int, str, datetime]] = [
        ("event", event.id, event.data.title, event.data.starts_at)
        for event in events_in_window(conn, morning, midnight)
        if not event.data.done
        and event.data.starts_at >= morning
        and (event.data.ends_at or event.data.starts_at) <= due_at
    ]
    leftovers += [
        ("reminder", reminder.id, reminder.data.text, reminder.data.due_at)
        for reminder in list_reminders(conn)
        if morning <= reminder.data.due_at <= due_at
    ]
    for kind, item_id, text, moment in leftovers:
        enqueue(
            conn,
            NewNotification(
                key=f"leftover:{today.isoformat()}:{kind}:{item_id}",
                kind="leftover",
                text=f"Не отмечено: {text}, {when_text(moment, now, home)}",
                due_at=due_at,
                expires_at=midnight,
                event_id=item_id if kind == "event" else None,
                reminder_id=item_id if kind == "reminder" else None,
                buttons=item_buttons(kind, item_id, moment),
            ),
            now,
        )


def collect_events(conn: sqlite3.Connection, now: datetime, home: ZoneInfo) -> None:
    rows = conn.execute(
        # starts_at > updated_at: an event entered after the fact needs no reminder.
        "SELECT " + EVENT_COLUMNS + " FROM events "  # noqa: S608
        "WHERE deleted = 0 AND done = 0 "
        "AND starts_at > ? AND starts_at > updated_at",
        (utc_text(now - CATCH_UP),),
    ).fetchall()
    for event in map(event_from_row, rows):
        due_at = event.data.starts_at - timedelta(minutes=event.data.remind_minutes)
        if not now - CATCH_UP < due_at <= now:
            continue
        when = when_text(event.data.starts_at, now, home)
        enqueue(
            conn,
            NewNotification(
                # A new time makes a new key, so a moved event reminds again.
                key=f"event:{event.id}:{utc_text(due_at)}",
                kind="event",
                text=f"{event.data.title}\n{when[0].upper()}{when[1:]}",
                due_at=due_at,
                expires_at=due_at + CATCH_UP,
                event_id=event.id,
                buttons=item_buttons("event", event.id, event.data.starts_at),
            ),
            now,
        )


def collect_outcomes(conn: sqlite3.Connection, now: datetime) -> None:
    """Ask how an event went, right after it ends (scenario 1 of decision C5)."""
    rows = conn.execute(
        "SELECT " + EVENT_COLUMNS + " FROM events "  # noqa: S608
        "WHERE deleted = 0 AND starts_at <= ? "
        "AND COALESCE(ends_at, starts_at) > ?",
        (utc_text(now), utc_text(now - CATCH_UP - DEFAULT_DURATION)),
    ).fetchall()
    for event in map(event_from_row, rows):
        end = event.data.ends_at or event.data.starts_at + DEFAULT_DURATION
        # created_at: an event entered after the fact is not asked about.
        if not now - CATCH_UP < end <= now or end <= event.created_at:
            continue
        enqueue(
            conn,
            NewNotification(
                key=f"event_outcome:{event.id}:{utc_text(end)}",
                kind="event_outcome",
                text=(
                    f"Как прошло «{event.data.title}»?\n"
                    "Ответь на это сообщение, и я сохраню итоги в заметку."
                ),
                due_at=end,
                expires_at=end + CATCH_UP,
                event_id=event.id,
            ),
            now,
        )


def collect_reminders(conn: sqlite3.Connection, now: datetime) -> None:
    rows = conn.execute(
        "SELECT " + REMINDER_COLUMNS + " FROM reminders "  # noqa: S608
        "WHERE deleted = 0 AND done = 0 AND due_at > ? AND due_at <= ?",
        (utc_text(now - CATCH_UP), utc_text(now)),
    ).fetchall()
    for reminder in map(reminder_from_row, rows):
        due_at = reminder.data.due_at
        enqueue(
            conn,
            NewNotification(
                key=f"reminder:{reminder.id}:{utc_text(due_at)}",
                kind="reminder",
                text=reminder.data.text,
                due_at=due_at,
                expires_at=due_at + CATCH_UP,
                reminder_id=reminder.id,
                buttons=item_buttons("reminder", reminder.id, due_at),
            ),
            now,
        )


def collect_cron_rules(conn: sqlite3.Connection, now: datetime, home: ZoneInfo) -> None:
    for rule in list_rules(conn):
        if not rule.data.enabled:
            continue
        prefix = f"cron:{rule.id}:"
        last = conn.execute(
            "SELECT MAX(due_at) FROM notifications WHERE key GLOB ?", (prefix + "*",)
        ).fetchone()[0]
        start = max(rule.updated_at, now - CATCH_UP)
        if last is not None:
            start = max(start, datetime.fromisoformat(last))
        schedule = CronSchedule(rule.data.cron, home)
        due_at = None
        # After downtime only the latest run matters, not every missed one.
        while (found := schedule.next_after(due_at or start)) and found <= now:
            due_at = found
        if due_at is not None:
            enqueue(
                conn,
                NewNotification(
                    key=prefix + utc_text(due_at),
                    kind="cron",
                    text=rule.data.text,
                    due_at=due_at,
                    expires_at=due_at + CATCH_UP,
                ),
                now,
            )
