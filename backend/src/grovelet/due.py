"""Find what has become due and put it into the outbox.

Nothing is scheduled ahead: each run compares the database with the clock. So
a moved event needs no rescheduling, and after downtime the same query catches
up (decision B5: up to 24 hours back).
"""

import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from grovelet.cron_rules import CronSchedule, list_rules
from grovelet.events import EVENT_COLUMNS, event_from_row, utc_text
from grovelet.notifications import NewNotification, enqueue
from grovelet.reminders import REMINDER_COLUMNS, reminder_from_row

CATCH_UP = timedelta(hours=24)


def collect_due(conn: sqlite3.Connection, now: datetime, home: ZoneInfo) -> None:
    collect_events(conn, now, home)
    collect_reminders(conn, now)
    collect_cron_rules(conn, now, home)


def when_text(moment: datetime, now: datetime, home: ZoneInfo) -> str:
    local = moment.astimezone(home)
    days = (local.date() - now.astimezone(home).date()).days
    day = {-1: "вчера", 0: "сегодня", 1: "завтра"}.get(days, f"{local:%d.%m}")
    return f"{day} в {local:%H:%M}"


def collect_events(conn: sqlite3.Connection, now: datetime, home: ZoneInfo) -> None:
    rows = conn.execute(
        # starts_at > updated_at: an event entered after the fact needs no reminder.
        "SELECT " + EVENT_COLUMNS + " FROM events "  # noqa: S608
        "WHERE deleted = 0 AND starts_at > ? AND starts_at > updated_at",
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
