import sqlite3
from datetime import timedelta

from grovelet.db import search_notes
from grovelet.event_notes import event_note_paths, link_note
from grovelet.events import EventInput, create_event, list_events
from grovelet.scheduler import Heartbeat
from grovelet.telegram.poller import Poller
from grovelet.vault import Vault
from tests.conftest import FakeClock
from tests.telegram_fake import FakeTelegram

HOUR = timedelta(hours=1)
QUESTION = (
    "Как прошло «Врач: осмотр»?\nОтветь на это сообщение, и я сохраню итоги в заметку."
)


def finish_event(
    conn: sqlite3.Connection, clock: FakeClock, heartbeat: Heartbeat
) -> int:
    """An event at 14:00-16:00 that has just ended and was asked about."""
    start = clock() + HOUR
    data = EventInput("Врач: осмотр", start, start + 2 * HOUR)
    with conn:
        event = create_event(conn, data, clock())
    clock.advance(3 * HOUR - timedelta(minutes=1))
    heartbeat.tick()
    clock.advance(timedelta(minutes=1))
    heartbeat.tick()
    return event.id


def test_answer_becomes_a_linked_note(
    conn: sqlite3.Connection,
    vault: Vault,
    clock: FakeClock,
    poller: Poller,
    telegram: FakeTelegram,
    telegram_heartbeat: Heartbeat,
) -> None:
    event_id = finish_event(conn, clock, telegram_heartbeat)
    assert telegram.texts == ["Врач: осмотр\nСегодня в 14:00", QUESTION]
    assert telegram.calls[-1][1]["reply_markup"]["force_reply"] is True

    telegram.reply("Всё хорошо")
    poller.poll()

    path = "events/2026-12-05 Врач осмотр.md"
    assert telegram.texts[-1] == f"Сохранил в заметку {path}"
    assert vault.read_note(path) == (
        "# Врач: осмотр\n\n05.12.2026 14:00\n\n## Итоги\n\nВсё хорошо\n"
    )
    assert event_note_paths(conn, event_id) == [path]
    assert [event.data.done for event in list_events(conn)] == [True]
    assert [hit.path for hit in search_notes(conn, "хорошо")] == [path]


def test_answer_goes_to_the_note_attached_before(
    conn: sqlite3.Connection,
    vault: Vault,
    clock: FakeClock,
    poller: Poller,
    telegram: FakeTelegram,
    telegram_heartbeat: Heartbeat,
) -> None:
    event_id = finish_event(conn, clock, telegram_heartbeat)
    vault.write_note("протокол.md", "# Протокол\n")
    with conn:
        link_note(conn, event_id, "протокол.md")

    telegram.reply("раз")
    poller.poll()

    assert vault.read_note("протокол.md") == "# Протокол\n\n## Итоги\n\nраз\n"


def test_two_answers_and_a_name_clash(
    conn: sqlite3.Connection,
    vault: Vault,
    clock: FakeClock,
    poller: Poller,
    telegram: FakeTelegram,
    telegram_heartbeat: Heartbeat,
) -> None:
    vault.write_note("events/2026-12-05 Врач осмотр.md", "чужая")
    finish_event(conn, clock, telegram_heartbeat)
    question = telegram.last_message_id
    for text in ("раз", "два"):
        telegram.write(text, reply_to_message={"message_id": question})
    poller.poll()

    assert vault.read_note("events/2026-12-05 Врач осмотр.md") == "чужая"
    content = vault.read_note("events/2026-12-05 Врач осмотр 2.md")
    assert content.endswith("## Итоги\n\nраз\n\nдва\n")


def test_reply_to_an_ordinary_message_is_quick_capture(
    conn: sqlite3.Connection, poller: Poller, telegram: FakeTelegram
) -> None:
    telegram.write("завтра в 15 врач", reply_to_message={"message_id": 5})
    poller.poll()
    assert [event.data.title for event in list_events(conn)] == ["врач"]


def test_event_entered_after_the_fact_is_not_asked_about(
    conn: sqlite3.Connection,
    clock: FakeClock,
    telegram: FakeTelegram,
    telegram_heartbeat: Heartbeat,
) -> None:
    with conn:
        create_event(conn, EventInput("Было", clock() - 3 * HOUR), clock())
    telegram_heartbeat.tick()
    assert telegram.texts == []
