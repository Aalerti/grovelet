import sqlite3
from datetime import time, timedelta

import pytest

from grovelet.config import Settings
from grovelet.events import EventInput, create_event, get_event
from grovelet.reminders import ReminderInput, create_reminder
from grovelet.scheduler import Heartbeat
from grovelet.telegram.poller import Poller
from grovelet.vault import Vault
from tests.conftest import FakeClock
from tests.telegram_fake import FakeTelegram

HOUR = timedelta(hours=1)


@pytest.fixture
def settings(settings: Settings) -> Settings:
    # A test starts at 13:00 at home.
    return settings.model_copy(update={"evening_review_time": time(13, 0)})


def test_review_is_saved_to_the_daily_note(
    conn: sqlite3.Connection,
    vault: Vault,
    clock: FakeClock,
    poller: Poller,
    telegram: FakeTelegram,
    telegram_heartbeat: Heartbeat,
) -> None:
    with conn:
        done = EventInput("Врач", clock() - 3 * HOUR, done=True)
        create_event(conn, done, clock())
        create_event(conn, EventInput("Кино", clock() + 5 * HOUR), clock())
    telegram_heartbeat.tick()

    assert telegram.texts == [
        "Как прошёл день, 5 декабря, суббота?\n\n"
        "✓ 10:00 Врач\n· 18:00 Кино\n\n"
        "Ответь на это сообщение, и я сохраню итоги в дневную заметку."
    ]
    telegram.reply("Хороший день")
    poller.poll()
    assert vault.read_note("daily/2026-12-05.md") == (
        "# 2026-12-05\n\n## Итоги дня\n\nХороший день\n"
    )


def test_leftovers_can_be_moved_once(
    conn: sqlite3.Connection,
    clock: FakeClock,
    poller: Poller,
    telegram: FakeTelegram,
    telegram_heartbeat: Heartbeat,
) -> None:
    yesterday, earlier = clock() - 20 * HOUR, clock() - 3 * HOUR
    with conn:
        event = create_event(conn, EventInput("Спорт", earlier), clock())
        create_event(conn, EventInput("Вчера", yesterday), clock())
        create_event(conn, EventInput("Идёт", earlier, clock() + HOUR), clock())
        create_reminder(conn, ReminderInput("Дуб", earlier - HOUR), yesterday)
    telegram_heartbeat.tick()
    telegram_heartbeat.tick()

    leftovers = [text for text in telegram.texts if text.startswith("Не отмечено")]
    assert sorted(leftovers) == [
        "Не отмечено: Дуб, сегодня в 09:00",
        "Не отмечено: Спорт, сегодня в 10:00",
    ]

    move = f"event:move:{event.id}:{int(earlier.timestamp())}"
    telegram.press(move)
    poller.poll()
    telegram.press(telegram.actions[1])
    poller.poll()
    moved = get_event(conn, event.id)
    assert moved is not None
    assert moved.data.starts_at == earlier + 24 * HOUR
