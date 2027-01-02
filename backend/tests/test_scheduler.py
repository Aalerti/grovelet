import sqlite3
from datetime import timedelta
from threading import Event

import pytest

from grovelet.config import Settings
from grovelet.cron_rules import CronRuleInput, create_rule, update_rule
from grovelet.events import EventInput, create_event, delete_event, update_event
from grovelet.notifications import Notification
from grovelet.reminders import ReminderInput, create_reminder
from grovelet.scheduler import Heartbeat
from tests.conftest import FakeClock

MINUTE = timedelta(minutes=1)
HOUR = timedelta(hours=1)


class FakeChannel:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.delivered = Event()

    def send(self, notification: Notification) -> str:
        self.sent.append(notification.text)
        self.delivered.set()
        return str(len(self.sent))


@pytest.fixture
def channel() -> FakeChannel:
    return FakeChannel()


@pytest.fixture
def heartbeat(
    settings: Settings,
    conn: sqlite3.Connection,  # creates the schema
    channel: FakeChannel,
    clock: FakeClock,
) -> Heartbeat:
    return Heartbeat(settings, {"telegram": channel}, clock)


def test_event_reminds_once_at_its_own_lead_time(
    heartbeat: Heartbeat,
    channel: FakeChannel,
    clock: FakeClock,
    conn: sqlite3.Connection,
) -> None:
    start = clock() + 2 * HOUR
    with conn:
        create_event(conn, EventInput("Врач", start, remind_minutes=30), clock())

    clock.advance(HOUR + 29 * MINUTE)
    heartbeat.tick()
    assert channel.sent == []

    clock.advance(MINUTE)
    heartbeat.tick()
    heartbeat.tick()
    assert channel.sent == ["Врач\nСегодня в 15:00"]


def test_moved_event_reminds_again_and_deleted_does_not(
    heartbeat: Heartbeat,
    channel: FakeChannel,
    clock: FakeClock,
    conn: sqlite3.Connection,
) -> None:
    with conn:
        moved = create_event(conn, EventInput("Врач", clock() + HOUR), clock())
        deleted = create_event(conn, EventInput("Отмена", clock() + HOUR), clock())
        delete_event(conn, deleted.id, clock())
    clock.advance(50 * MINUTE)
    heartbeat.tick()
    assert len(channel.sent) == 1

    with conn:
        later = EventInput("Врач", clock() + HOUR)
        update_event(conn, moved.id, later, clock())
    heartbeat.tick()
    assert len(channel.sent) == 1
    clock.advance(50 * MINUTE)
    heartbeat.tick()
    assert len(channel.sent) == 2


def test_event_recorded_after_the_fact_is_silent(
    heartbeat: Heartbeat,
    channel: FakeChannel,
    clock: FakeClock,
    conn: sqlite3.Connection,
) -> None:
    with conn:
        create_event(conn, EventInput("Вчера", clock() - HOUR), clock())
    heartbeat.tick()
    assert channel.sent == []


def test_downtime_catches_up_within_a_day(
    heartbeat: Heartbeat,
    channel: FakeChannel,
    clock: FakeClock,
    conn: sqlite3.Connection,
) -> None:
    with conn:
        for text, due in (("старое", HOUR), ("свежее", 3 * HOUR)):
            create_reminder(conn, ReminderInput(text, clock() + due), clock())
        done = ReminderInput("сделано", clock() + 3 * HOUR, done=True)
        create_reminder(conn, done, clock())

    clock.advance(26 * HOUR)
    heartbeat.tick()

    assert channel.sent == ["свежее"]


def test_cron_rule_sends_only_the_latest_missed_run(
    heartbeat: Heartbeat,
    channel: FakeChannel,
    clock: FakeClock,
    conn: sqlite3.Connection,
) -> None:
    hourly = CronRuleInput("Вода", "0 * * * *")
    with conn:
        rule = create_rule(conn, hourly, clock())
    heartbeat.tick()
    assert channel.sent == []  # created exactly on the hour: no message about the past

    clock.advance(5 * HOUR + MINUTE)
    heartbeat.tick()
    heartbeat.tick()
    assert channel.sent == ["Вода"]

    with conn:
        update_rule(conn, rule.id, CronRuleInput("Вода", "0 * * * *", False), clock())
    clock.advance(HOUR)
    heartbeat.tick()
    assert len(channel.sent) == 1


def test_background_thread_delivers(
    heartbeat: Heartbeat,
    channel: FakeChannel,
    clock: FakeClock,
    conn: sqlite3.Connection,
) -> None:
    with conn:
        create_reminder(conn, ReminderInput("дуб", clock()), clock())
    heartbeat.start()
    try:
        assert channel.delivered.wait(timeout=10)
    finally:
        heartbeat.stop()
    assert channel.sent == ["дуб"]
