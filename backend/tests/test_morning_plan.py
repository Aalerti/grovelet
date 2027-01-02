import sqlite3
from datetime import time, timedelta

import pytest

from grovelet.config import Settings
from grovelet.scheduler import Heartbeat
from grovelet.telegram.poller import Poller
from grovelet.vault import Vault
from tests.conftest import FakeClock
from tests.telegram_fake import FakeTelegram

NOTE = "daily/2026-12-05.md"


@pytest.fixture
def settings(settings: Settings) -> Settings:
    # It is 13:00 at home when a test starts.
    return settings.model_copy(update={"morning_plan_time": time(13, 0)})


def test_answer_becomes_a_list_in_the_daily_note(
    conn: sqlite3.Connection,
    vault: Vault,
    poller: Poller,
    telegram: FakeTelegram,
    telegram_heartbeat: Heartbeat,
) -> None:
    telegram_heartbeat.tick()
    telegram_heartbeat.tick()
    assert len(telegram.texts) == 1
    assert telegram.texts[0].startswith("Что сегодня главное?")
    assert telegram.calls[-1][1]["reply_markup"]["force_reply"] is True

    telegram.reply("Посадить дуб\n\n- Полить клён\n* Отдохнуть")
    poller.poll()

    assert telegram.texts[-1] == f"Сохранил в заметку {NOTE}"
    assert vault.read_note(NOTE) == (
        "# 2026-12-05\n\n## Приоритеты\n\n- Посадить дуб\n- Полить клён\n- Отдохнуть\n"
    )


def test_answer_after_midnight_belongs_to_the_day_of_the_question(
    conn: sqlite3.Connection,
    vault: Vault,
    clock: FakeClock,
    poller: Poller,
    telegram: FakeTelegram,
    telegram_heartbeat: Heartbeat,
) -> None:
    vault.write_note(NOTE, "# 2026-12-05\n\nМоя запись\n")
    telegram_heartbeat.tick()
    clock.advance(timedelta(hours=12))
    telegram.reply("Дуб")
    poller.poll()

    assert vault.list_notes() == [NOTE]
    assert vault.read_note(NOTE) == (
        "# 2026-12-05\n\nМоя запись\n\n## Приоритеты\n\n- Дуб\n"
    )
