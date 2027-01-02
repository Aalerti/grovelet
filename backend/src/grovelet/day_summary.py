"""Texts of the daily messages: templates, no AI (B2, C5, D4)."""

import sqlite3
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from grovelet.event_windows import events_in_window
from grovelet.events import Event
from grovelet.reminders import list_reminders

_WEEKDAYS = (
    "понедельник",
    "вторник",
    "среда",
    "четверг",
    "пятница",
    "суббота",
    "воскресенье",
)
_MONTHS = (
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
)


def day_bounds(day: date, home: ZoneInfo) -> tuple[datetime, datetime]:
    """Local midnights; on a clock change the day is 23 or 25 hours long."""
    return (
        datetime.combine(day, time(), home),
        datetime.combine(day + timedelta(days=1), time(), home),
    )


def day_title(day: date) -> str:
    return f"{day.day} {_MONTHS[day.month - 1]}, {_WEEKDAYS[day.weekday()]}"


def event_line(event: Event, day: date, home: ZoneInfo) -> str:
    start = event.data.starts_at.astimezone(home)
    line = f"{start:%H:%M}" if start.date() == day else f"с {start:%d.%m %H:%M}"
    if event.data.ends_at is not None:
        end = event.data.ends_at.astimezone(home)
        line += f"–{end:%H:%M}" if end.date() == day else f" до {end:%d.%m %H:%M}"
    return f"{line} {event.data.title}"


def day_summary(conn: sqlite3.Connection, day: date, home: ZoneInfo) -> str:
    start, end = day_bounds(day, home)
    parts = [f"Сегодня {day_title(day)}"]
    events = events_in_window(conn, start, end)
    if events:
        parts.append("\n".join(event_line(event, day, home) for event in events))
    else:
        parts.append("Событий нет")
    reminders = [
        f"{item.data.due_at.astimezone(home):%H:%M} {item.data.text}"
        for item in list_reminders(conn)
        if start <= item.data.due_at < end
    ]
    if reminders:
        parts.append("Напоминания:\n" + "\n".join(reminders))
    return "\n\n".join(parts)


def morning_question(conn: sqlite3.Connection, day: date, home: ZoneInfo) -> str:
    """Scenario 2 of decision C5."""
    return (
        "Что сегодня главное?\n"
        "Ответь на это сообщение, каждое дело с новой строки. "
        "Я запишу приоритеты в дневную заметку."
    )


def evening_question(conn: sqlite3.Connection, day: date, home: ZoneInfo) -> str:
    """Scenario 3 of decision C5."""
    events = events_in_window(conn, *day_bounds(day, home))
    lines = [
        ("✓ " if event.data.done else "· ") + event_line(event, day, home)
        for event in events
    ]
    parts = [f"Как прошёл день, {day_title(day)}?"]
    if lines:
        parts.append("\n".join(lines))
    parts.append("Ответь на это сообщение, и я сохраню итоги в дневную заметку.")
    return "\n\n".join(parts)
