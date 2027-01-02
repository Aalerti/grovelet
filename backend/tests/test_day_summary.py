import sqlite3
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from grovelet.config import Settings
from grovelet.day_summary import day_bounds, day_summary
from grovelet.due import collect_due
from grovelet.events import EventInput, create_event
from grovelet.reminders import ReminderInput, create_reminder
from tests.conftest import FakeClock

HOME = ZoneInfo("Europe/Moscow")
DAY = date(2026, 12, 5)


def at(hour: int, day: int = 5) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=HOME)


def test_summary_lists_the_local_day(conn: sqlite3.Connection) -> None:
    for data in (
        EventInput("Врач", at(15)),
        EventInput("Встреча", at(10), at(11)),
        EventInput("Поездка", at(20, 4), at(9, 6)),
        EventInput("Завтра", at(0, 6)),
    ):
        create_event(conn, data, at(0))
    create_reminder(conn, ReminderInput("Полить дуб", at(12)), at(0))
    create_reminder(conn, ReminderInput("Сделано", at(12), done=True), at(0))
    create_reminder(conn, ReminderInput("Завтра", at(0, 6)), at(0))

    assert day_summary(conn, DAY, HOME) == (
        "Сегодня 5 декабря, суббота\n\n"
        "с 04.12 20:00 до 06.12 09:00 Поездка\n"
        "10:00–11:00 Встреча\n"
        "15:00 Врач\n\n"
        "Напоминания:\n12:00 Полить дуб"
    )


def test_free_day(conn: sqlite3.Connection) -> None:
    text = day_summary(conn, DAY, HOME)
    assert text == "Сегодня 5 декабря, суббота\n\nСобытий нет"


def test_day_with_a_clock_change_is_25_hours_long() -> None:
    start, end = day_bounds(date(2026, 10, 25), ZoneInfo("Europe/Berlin"))
    assert end.astimezone(UTC) - start.astimezone(UTC) == timedelta(hours=25)


def test_summary_is_queued_once_a_day_after_its_time(
    conn: sqlite3.Connection, settings: Settings, clock: FakeClock
) -> None:
    settings = settings.model_copy(update={"summary_time": time(14, 0)})

    def keys() -> list[str]:
        collect_due(conn, clock(), settings)
        rows = conn.execute("SELECT key FROM notifications ORDER BY id")
        return [row[0] for row in rows]

    assert keys() == []  # it is 13:00 at home
    clock.advance(timedelta(hours=1))
    assert keys() == ["summary:2026-12-05"]
    clock.advance(timedelta(hours=10))  # midnight: the new day waits for its time
    assert keys() == ["summary:2026-12-05"]
    clock.advance(timedelta(hours=14))
    assert keys() == ["summary:2026-12-05", "summary:2026-12-06"]

    expires = conn.execute("SELECT expires_at FROM notifications").fetchone()[0]
    assert expires == "2026-12-05T21:00:00.000000+00:00"  # midnight in Moscow
