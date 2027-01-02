"""Answers to the bot's questions.

The owner answers with Telegram's "reply", so an answer always names its
question. Several questions can wait at once, and a plain message is still
quick capture.
"""

import re
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime

from grovelet.daily import append_to_note, ensure_daily
from grovelet.event_notes import event_note_paths, link_note
from grovelet.events import Event, get_event, update_event
from grovelet.notes import save_note
from grovelet.telegram.answer import Answer, Context

OUTCOME_HEADING = "Итоги"
PLAN_HEADING = "Приоритеты"
REVIEW_HEADING = "Итоги дня"
_NOT_IN_NAMES = re.compile(r'[\x00-\x1f<>:"/|?*\\#^\[\]]+')


def on_outcome(ctx: Context, question: sqlite3.Row, text: str) -> Answer:
    """Save how the event went into the note that belongs to it."""
    event = get_event(ctx.conn, int(question["event_id"]))
    if event is None:
        return Answer("Этого события уже нет в календаре.")
    path = _event_note(ctx, event)
    append_to_note(ctx.conn, ctx.vault, path, OUTCOME_HEADING, text)
    if not event.data.done:  # it happened, so the evening review can skip it
        update_event(ctx.conn, event.id, replace(event.data, done=True), ctx.now)
    return Answer(f"Сохранил в заметку {path}")


def _event_note(ctx: Context, event: Event) -> str:
    """The note already attached to the event, or a new one."""
    for path in event_note_paths(ctx.conn, event.id):
        if ctx.vault.has_note(path):
            return path
    start = event.data.starts_at.astimezone(ctx.home)
    name = " ".join(_NOT_IN_NAMES.sub(" ", event.data.title).split())[:80].strip(" .")
    base = f"events/{start:%Y-%m-%d} {name or 'событие'}"
    path, number = f"{base}.md", 2
    while ctx.vault.has_note(path):  # a note of another event with the same title
        path, number = f"{base} {number}.md", number + 1
    content = f"# {event.data.title}\n\n{start:%d.%m.%Y %H:%M}\n"
    save_note(ctx.conn, ctx.vault, path, content, base_hash=None)
    link_note(ctx.conn, event.id, path)
    return path


def on_plan(ctx: Context, question: sqlite3.Row, text: str) -> Answer:
    """Turn every line of the answer into a list item."""
    items = (line.strip().lstrip("-*• ").strip() for line in text.splitlines())
    return _save_to_daily(
        ctx, question, PLAN_HEADING, "\n".join(f"- {item}" for item in items if item)
    )


def on_review(ctx: Context, question: sqlite3.Row, text: str) -> Answer:
    return _save_to_daily(ctx, question, REVIEW_HEADING, text)


def _save_to_daily(
    ctx: Context, question: sqlite3.Row, heading: str, text: str
) -> Answer:
    # The day of the question: an answer after midnight still belongs to it.
    day = datetime.fromisoformat(question["due_at"]).astimezone(ctx.home).date()
    note = ensure_daily(ctx.conn, ctx.vault, day)
    append_to_note(ctx.conn, ctx.vault, note.info.path, heading, text)
    return Answer(f"Сохранил в заметку {note.info.path}")


ReplyHandler = Callable[[Context, sqlite3.Row, str], Answer]
REPLIES: Mapping[str, ReplyHandler] = {
    "event_outcome": on_outcome,
    "morning_plan": on_plan,
    "evening_review": on_review,
}


def on_reply(ctx: Context, message_id: int, text: str) -> Answer | None:
    """Handle an answer to a question; None means it was not a question."""
    question = ctx.conn.execute(
        "SELECT n.* FROM deliveries s "
        "JOIN notifications n ON n.id = s.notification_id "
        "JOIN devices d ON d.id = s.device_id AND d.kind = 'telegram' "
        "WHERE s.external_id = ?",
        (str(message_id),),
    ).fetchone()
    handler = REPLIES.get(question["kind"]) if question is not None else None
    return handler(ctx, question, text) if handler is not None else None
