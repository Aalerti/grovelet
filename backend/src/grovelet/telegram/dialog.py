"""What the bot says and does, without any networking.

Handlers read and write through the Context and return an Answer. The poller
sends it after the transaction is committed.
"""

from collections.abc import Callable, Mapping
from datetime import datetime

from grovelet.buttons import Button
from grovelet.capture.service import Draft, capture_phrase
from grovelet.due import when_text
from grovelet.events import EventInput, create_event, utc_text
from grovelet.telegram.answer import ALREADY_DONE, Answer, Context
from grovelet.telegram.item_actions import on_event, on_reminder

HELP = (
    "Напиши фразу с датой и временем, и я создам событие.\n\n"
    "Например: «завтра в 15 стоматолог» или «in 2 hours call mom»."
)
ONLY_TEXT = "Пока я понимаю только текст."
NO_DATE = "Не нашёл ни даты, ни времени. Например: «завтра в 15 стоматолог»."
NO_TITLE = "Понял время, но не название. Напиши всё одной фразой."


def on_text(ctx: Context, text: str) -> Answer:
    if text.startswith("/"):
        return Answer(HELP)
    result = capture_phrase(ctx.conn, text, ctx.now, ctx.home)
    if not isinstance(result, Draft):
        when = when_text(result.data.starts_at, ctx.now, ctx.home)
        return Answer(f"Записал: {result.data.title}, {when}")
    if result.starts_at is None:
        return Answer(NO_DATE)
    if not result.title:
        return Answer(NO_TITLE)
    draft_id = ctx.conn.execute(
        "INSERT INTO capture_drafts (title, starts_at) VALUES (?, ?)",
        (result.title, utc_text(result.starts_at)),
    ).lastrowid
    when = when_text(result.starts_at, ctx.now, ctx.home)
    return Answer(
        f"Понял так: {result.title}, {when}. Создать?",
        (
            Button("Создать", f"draft:yes:{draft_id}"),
            Button("Не надо", f"draft:no:{draft_id}"),
        ),
    )


def on_draft(ctx: Context, args: list[str]) -> Answer:
    choice, draft_id = args
    # Deleting first makes a second press of the button harmless.
    row = ctx.conn.execute(
        "DELETE FROM capture_drafts WHERE id = ? RETURNING title, starts_at",
        (int(draft_id),),
    ).fetchone()
    if row is None:
        return Answer(ALREADY_DONE)
    if choice != "yes":
        return Answer("Хорошо, не создаю.")
    data = EventInput(row["title"], datetime.fromisoformat(row["starts_at"]))
    create_event(ctx.conn, data, ctx.now)
    return Answer("Записал.")


ACTIONS: Mapping[str, Callable[[Context, list[str]], Answer]] = {
    "draft": on_draft,
    "event": on_event,
    "reminder": on_reminder,
}


def on_button(ctx: Context, action: str) -> Answer:
    name, *args = action.split(":")
    handler = ACTIONS.get(name)
    return handler(ctx, args) if handler else Answer(ALREADY_DONE)
