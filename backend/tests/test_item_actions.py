import sqlite3
from datetime import timedelta

import pytest

from grovelet.config import Settings
from grovelet.events import EventInput, create_event, get_event
from grovelet.reminders import ReminderInput, create_reminder, get_reminder
from grovelet.scheduler import Heartbeat
from grovelet.telegram.channel import TelegramChannel
from grovelet.telegram.poller import Poller
from tests.conftest import FakeClock
from tests.telegram_fake import OWNER, FakeTelegram

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)


@pytest.fixture
def heartbeat(
    settings: Settings, telegram: FakeTelegram, clock: FakeClock
) -> Heartbeat:
    channel = TelegramChannel(telegram.client, OWNER)
    return Heartbeat(settings, {"telegram": channel}, clock)


@pytest.fixture
def event_id(
    conn: sqlite3.Connection,
    clock: FakeClock,
    heartbeat: Heartbeat,
) -> int:
    """An event at 14:00-15:00 whose reminder has just been sent."""
    start = clock() + HOUR
    with conn:
        event = create_event(conn, EventInput("Врач", start, start + HOUR), clock())
    clock.advance(HOUR - timedelta(minutes=15))
    heartbeat.tick()
    return event.id


def press(poller: Poller, telegram: FakeTelegram, number: int) -> str:
    """Press a button of the last message and return what the bot added."""
    telegram.press(telegram.actions[number])
    poller.poll()
    return telegram.texts[-1].removeprefix("Вопрос\n\n")


def test_done(
    event_id: int,
    poller: Poller,
    telegram: FakeTelegram,
    conn: sqlite3.Connection,
) -> None:
    assert press(poller, telegram, 0) == "Сделано."

    event = get_event(conn, event_id)
    assert event is not None
    assert event.data.done
    assert telegram.actions == []


def test_cancel_twice(
    event_id: int,
    poller: Poller,
    telegram: FakeTelegram,
    conn: sqlite3.Connection,
) -> None:
    cancel = telegram.actions[2]
    assert press(poller, telegram, 2) == "Отменил."
    assert get_event(conn, event_id) is None

    telegram.press(cancel)
    poller.poll()
    assert telegram.texts[-1].endswith("Этого уже нет в календаре.")


def test_move_keeps_duration_and_reminds_again(
    event_id: int,
    poller: Poller,
    telegram: FakeTelegram,
    heartbeat: Heartbeat,
    conn: sqlite3.Connection,
    clock: FakeClock,
) -> None:
    before = get_event(conn, event_id)
    assert before is not None
    old_move = telegram.actions[1]
    assert press(poller, telegram, 1) == "На когда перенести?"
    assert press(poller, telegram, 1) == "Перенёс на завтра в 14:00."

    after = get_event(conn, event_id)
    assert after is not None
    assert after.data.starts_at == before.data.starts_at + DAY
    assert after.data.ends_at == before.data.starts_at + DAY + HOUR

    telegram.press(old_move)  # a button of the old message
    poller.poll()
    assert telegram.texts[-1].endswith("Время уже изменилось: завтра в 14:00.")

    clock.advance(DAY)
    heartbeat.tick()
    assert telegram.texts[-1] == "Врач\nСегодня в 14:00"


def test_late_answer_offers_only_future_times(
    event_id: int,
    poller: Poller,
    telegram: FakeTelegram,
    clock: FakeClock,
) -> None:
    clock.advance(3 * DAY)
    press(poller, telegram, 1)

    targets = [int(action.split(":")[-1]) for action in telegram.actions]
    assert all(target > clock().timestamp() for target in targets)


def test_reminder_buttons(
    poller: Poller,
    telegram: FakeTelegram,
    heartbeat: Heartbeat,
    conn: sqlite3.Connection,
    clock: FakeClock,
) -> None:
    with conn:
        reminder = create_reminder(conn, ReminderInput("дуб", clock()), clock())
    heartbeat.tick()
    done = telegram.actions[0]
    press(poller, telegram, 1)
    assert press(poller, telegram, 0) == "Перенёс на сегодня в 14:00."

    telegram.press(done)
    poller.poll()
    moved = get_reminder(conn, reminder.id)
    assert moved is not None
    assert moved.data == ReminderInput("дуб", clock() + HOUR, done=True)
