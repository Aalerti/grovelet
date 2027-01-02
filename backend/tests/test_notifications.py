import sqlite3
from datetime import timedelta

import pytest

from grovelet.devices import register_device, update_device
from grovelet.notifications import (
    ChannelDown,
    MessageRejected,
    NewNotification,
    Notification,
    deliver_pending,
    enqueue,
)
from grovelet.reminders import ReminderInput, create_reminder, delete_reminder
from tests.conftest import FakeClock

HOUR = timedelta(hours=1)


class FakeChannel:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.error: Exception | None = None

    def send(self, notification: Notification) -> str:
        if self.error is not None:
            raise self.error
        self.sent.append(notification.text)
        return f"message-{len(self.sent)}"


@pytest.fixture
def channel() -> FakeChannel:
    return FakeChannel()


def put(
    conn: sqlite3.Connection,
    clock: FakeClock,
    text: str,
    reminder_id: int | None = None,
) -> bool:
    """Queue a notification that is due now and expires in an hour."""
    now = clock()
    item = NewNotification(
        f"test:{text}", "cron", text, now, now + HOUR, reminder_id=reminder_id
    )
    with conn:
        return enqueue(conn, item, now)


def test_same_key_is_queued_and_sent_once(
    conn: sqlite3.Connection, channel: FakeChannel, clock: FakeClock
) -> None:
    assert put(conn, clock, "дуб")
    assert not put(conn, clock, "дуб")

    deliver_pending(conn, {"telegram": channel}, clock())
    deliver_pending(conn, {"telegram": channel}, clock())

    assert channel.sent == ["дуб"]
    row = conn.execute("SELECT external_id, error FROM deliveries").fetchone()
    assert tuple(row) == ("message-1", None)


def test_network_failure_delays_the_message(
    conn: sqlite3.Connection, channel: FakeChannel, clock: FakeClock
) -> None:
    put(conn, clock, "дуб")
    channel.error = ChannelDown("timeout")
    deliver_pending(conn, {"telegram": channel}, clock())

    channel.error = None
    deliver_pending(conn, {"telegram": channel}, clock())

    assert channel.sent == ["дуб"]


def test_refused_message_is_not_repeated(
    conn: sqlite3.Connection, channel: FakeChannel, clock: FakeClock
) -> None:
    put(conn, clock, "дуб")
    channel.error = MessageRejected("bad request")
    deliver_pending(conn, {"telegram": channel}, clock())

    channel.error = None
    deliver_pending(conn, {"telegram": channel}, clock())

    assert channel.sent == []
    assert conn.execute("SELECT error FROM deliveries").fetchone()[0] == "bad request"


def test_expired_and_orphaned_messages_are_dropped(
    conn: sqlite3.Connection, channel: FakeChannel, clock: FakeClock
) -> None:
    with conn:
        reminder = create_reminder(conn, ReminderInput("клён", clock()), clock())
    put(conn, clock, "клён", reminder.id)
    with conn:
        delete_reminder(conn, reminder.id, clock())
    deliver_pending(conn, {"telegram": channel}, clock())

    put(conn, clock, "дуб")
    deliver_pending(conn, {"telegram": channel}, clock() + HOUR)

    assert channel.sent == []


def test_every_enabled_device_gets_its_own_copy(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    bot, phone = FakeChannel(), FakeChannel()
    channels = {"telegram": bot, "android": phone}
    with conn:
        register_device(conn, "Pixel", "android", clock())
        register_device(conn, "Ноутбук", "desktop", clock())  # notifies by itself
    put(conn, clock, "раз")
    deliver_pending(conn, channels, clock())

    with conn:
        update_device(conn, 1, "Telegram", False)
        # A device added later does not receive the backlog.
        register_device(conn, "Новый", "android", clock() + HOUR)
    put(conn, clock, "два")
    deliver_pending(conn, channels, clock())

    assert bot.sent == ["раз"]
    assert phone.sent == ["раз", "два"]
