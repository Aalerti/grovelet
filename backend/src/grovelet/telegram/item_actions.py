"""Buttons under events and reminders: done, move, cancel."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from grovelet.buttons import Button, ItemKind, stamp
from grovelet.due import when_text
from grovelet.events import EventInput, delete_event, get_event, update_event
from grovelet.reminders import delete_reminder, get_reminder, update_reminder
from grovelet.telegram.answer import ALREADY_DONE, Answer, Context

GONE = Answer("Этого уже нет в календаре.")
DONE = Answer("Сделано.")
CANCELLED = Answer("Отменил.")


def on_event(ctx: Context, args: list[str]) -> Answer:
    action, event_id = args[0], int(args[1])
    event = get_event(ctx.conn, event_id)
    if event is None:
        return GONE
    if action == "done":
        update_event(ctx.conn, event_id, replace(event.data, done=True), ctx.now)
        return DONE
    if action == "cancel":
        delete_event(ctx.conn, event_id, ctx.now)
        return CANCELLED
    moment = event.data.starts_at
    answer, target = _move(ctx, "event", event_id, moment, args)
    if target is not None:
        moved = shift_event(event.data, target)
        update_event(ctx.conn, event_id, moved, ctx.now)
    return answer


def on_reminder(ctx: Context, args: list[str]) -> Answer:
    action, reminder_id = args[0], int(args[1])
    reminder = get_reminder(ctx.conn, reminder_id)
    if reminder is None:
        return GONE
    if action == "done":
        data = replace(reminder.data, done=True)
        update_reminder(ctx.conn, reminder_id, data, ctx.now)
        return DONE
    if action == "cancel":
        delete_reminder(ctx.conn, reminder_id, ctx.now)
        return CANCELLED
    moment = reminder.data.due_at
    answer, target = _move(ctx, "reminder", reminder_id, moment, args)
    if target is not None:
        data = replace(reminder.data, due_at=target, done=False)
        update_reminder(ctx.conn, reminder_id, data, ctx.now)
    return answer


def shift_event(data: EventInput, start: datetime) -> EventInput:
    """Move an event keeping its duration."""
    end = data.ends_at
    if end is not None:
        end = start + (end - data.starts_at)
    return replace(data, starts_at=start, ends_at=end, done=False)


def _move(
    ctx: Context, kind: ItemKind, item_id: int, moment: datetime, args: list[str]
) -> tuple[Answer, datetime | None]:
    """First press offers new times, the second one names the chosen time."""
    expected = int(args[2])
    if stamp(moment) != expected:
        when = when_text(moment, ctx.now, ctx.home)
        return Answer(f"Время уже изменилось: {when}."), None
    if args[0] == "to":
        target = datetime.fromtimestamp(int(args[3]), UTC)
        return Answer(f"Перенёс на {when_text(target, ctx.now, ctx.home)}."), target
    if args[0] != "move":
        return Answer(ALREADY_DONE), None

    def button(label: str, target: datetime) -> Button:
        when = when_text(target, ctx.now, ctx.home)
        action = f"{kind}:to:{item_id}:{expected}:{stamp(target)}"
        return Button(f"{label}: {when}", action)

    local, now = moment.astimezone(ctx.home), ctx.now.astimezone(ctx.home)
    # Count from today, so a late answer never offers a time in the past.
    hour_later = max(local, now.replace(second=0, microsecond=0)) + timedelta(hours=1)
    day = max(local.date(), now.date())
    same_time = local.timetz()
    choices = (
        button("Через час", hour_later),
        button("Завтра", datetime.combine(day + timedelta(days=1), same_time)),
        button("Через неделю", datetime.combine(day + timedelta(days=7), same_time)),
    )
    return Answer("На когда перенести?", choices), None
