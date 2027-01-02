import sqlite3

import httpx
import pytest

from grovelet.config import Settings
from grovelet.events import list_events
from grovelet.telegram import poller as poller_module
from grovelet.telegram.answer import Answer, Context
from grovelet.telegram.dialog import HELP, NO_DATE, NO_TITLE, ONLY_TEXT
from grovelet.telegram.poller import Poller
from grovelet.vault import Vault
from tests.conftest import FakeClock
from tests.telegram_fake import OWNER, FakeTelegram


def titles(conn: sqlite3.Connection) -> list[str]:
    return [event.data.title for event in list_events(conn)]


def test_clear_phrase_is_saved_at_once(
    poller: Poller, telegram: FakeTelegram, conn: sqlite3.Connection
) -> None:
    telegram.write("завтра в 15 стоматолог")
    poller.poll()
    poller.poll()  # the saved offset hides handled updates

    assert titles(conn) == ["стоматолог"]
    assert telegram.texts == ["Записал: стоматолог, завтра в 15:00"]


def test_uncertain_phrase_waits_for_a_button(
    poller: Poller, telegram: FakeTelegram, conn: sqlite3.Connection
) -> None:
    telegram.write("завтра стоматолог")
    poller.poll()
    assert telegram.texts == ["Понял так: стоматолог, завтра в 09:00. Создать?"]
    assert titles(conn) == []
    yes, _ = telegram.actions

    telegram.press(yes)
    telegram.press(yes)  # an impatient second press
    poller.poll()

    assert titles(conn) == ["стоматолог"]
    assert telegram.texts[1:] == [
        "Вопрос\n\nЗаписал.",
        "Вопрос\n\nЭто уже обработано.",
    ]
    assert telegram.actions == []


def test_draft_can_be_declined(
    poller: Poller, telegram: FakeTelegram, conn: sqlite3.Connection
) -> None:
    telegram.write("завтра стоматолог")
    poller.poll()
    telegram.press(telegram.actions[1])
    poller.poll()

    assert titles(conn) == []
    assert telegram.texts[-1] == "Вопрос\n\nХорошо, не создаю."


def test_replies_when_there_is_nothing_to_save(
    poller: Poller, telegram: FakeTelegram, conn: sqlite3.Connection
) -> None:
    for text in ("/start", "купить хлеб", "завтра в 15", ""):
        telegram.write(text)
    telegram.press("unknown:1")
    poller.poll()

    assert telegram.texts[:4] == [HELP, NO_DATE, NO_TITLE, ONLY_TEXT]
    assert telegram.texts[4].endswith("Это уже обработано.")
    assert titles(conn) == []


def test_strangers_are_ignored(
    poller: Poller, telegram: FakeTelegram, conn: sqlite3.Connection
) -> None:
    telegram.write("завтра в 15 взлом", sender=666)
    telegram.write("завтра в 15 взлом", chat={"id": -5})  # the owner, but in a group
    telegram.press("draft:yes:1", sender=666)
    poller.poll()
    poller.poll()

    assert titles(conn) == []
    assert [method for method, _ in telegram.calls] == ["getUpdates", "getUpdates"]
    assert telegram.calls[-1][1]["offset"] == 4


def test_log_helps_to_find_the_chat_id(
    settings: Settings,
    conn: sqlite3.Connection,
    vault: Vault,
    telegram: FakeTelegram,
    clock: FakeClock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    unset = settings.model_copy(update={"telegram_chat_id": None})
    telegram.write("/start")
    Poller(unset, vault, telegram.client, clock).poll()

    assert f"GROVELET_TELEGRAM_CHAT_ID={OWNER}" in caplog.text
    assert telegram.texts == []


def test_broken_update_is_rolled_back_and_skipped(
    poller: Poller,
    telegram: FakeTelegram,
    conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(ctx: Context, text: str) -> Answer:
        ctx.conn.execute("INSERT INTO tags (note, tag) VALUES ('a.md', 'x')")
        raise RuntimeError("bug")

    monkeypatch.setattr(poller_module, "on_text", fail)
    telegram.write("завтра в 15 врач")
    poller.poll()
    poller.poll()

    assert telegram.texts == [poller_module.FAILED.text]
    assert conn.execute("SELECT COUNT(*) FROM tags").fetchone()[0] == 0


def test_lost_reply_does_not_repeat_the_event(
    poller: Poller, telegram: FakeTelegram, conn: sqlite3.Connection
) -> None:
    telegram.write("завтра в 15 врач")
    updates = {"ok": True, "result": telegram.updates}
    telegram.failure = httpx.Response(200, json=updates)  # no message_id in it
    with pytest.raises(TypeError):
        poller.poll()
    telegram.failure = None
    poller.poll()

    assert titles(conn) == ["врач"]
