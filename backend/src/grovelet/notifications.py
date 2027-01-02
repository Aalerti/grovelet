"""Outbox of notifications: decide once, deliver to every device.

What to say is stored before anything is sent. A crash or a network failure
delays a message instead of losing it, and the unique key keeps the same
reminder from being created twice.
"""

import json
import logging
import sqlite3
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Protocol

from grovelet.buttons import Button
from grovelet.events import utc_text

logger = logging.getLogger(__name__)

# These ask something: the channel invites the owner to write an answer.
QUESTIONS = frozenset({"event_outcome", "morning_plan", "evening_review"})


@dataclass(frozen=True)
class NewNotification:
    key: str
    kind: str
    text: str
    due_at: datetime
    expires_at: datetime
    event_id: int | None = None
    reminder_id: int | None = None
    buttons: tuple[Button, ...] = ()


@dataclass(frozen=True)
class Notification:
    id: int
    kind: str
    text: str
    event_id: int | None
    reminder_id: int | None
    buttons: tuple[Button, ...] = ()


class ChannelDown(Exception):
    """The service is unreachable now; the message waits for the next run."""


class MessageRejected(Exception):
    """The service refused this message; sending it again will not help."""


class Channel(Protocol):
    def send(self, notification: Notification) -> str:
        """Deliver and return the ID of the message in the service."""


def enqueue(conn: sqlite3.Connection, item: NewNotification, now: datetime) -> bool:
    cursor = conn.execute(
        "INSERT OR IGNORE INTO notifications "
        "(key, kind, text, event_id, reminder_id, buttons, "
        "due_at, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            item.key,
            item.kind,
            item.text,
            item.event_id,
            item.reminder_id,
            json.dumps([asdict(button) for button in item.buttons]),
            utc_text(item.due_at),
            utc_text(item.expires_at),
            utc_text(now),
        ),
    )
    return cursor.rowcount == 1


def is_queued(conn: sqlite3.Connection, key: str) -> bool:
    row = conn.execute("SELECT 1 FROM notifications WHERE key = ?", (key,)).fetchone()
    return row is not None


_PENDING = """
SELECT n.id, n.kind, n.text, n.event_id, n.reminder_id, n.buttons,
       d.id AS device_id, d.kind AS device_kind
FROM notifications n
JOIN devices d ON d.enabled = 1 AND d.created_at <= n.created_at
LEFT JOIN deliveries s ON s.notification_id = n.id AND s.device_id = d.id
LEFT JOIN events e ON e.id = n.event_id
LEFT JOIN reminders r ON r.id = n.reminder_id
WHERE s.notification_id IS NULL
  AND n.expires_at > ?
  AND COALESCE(e.deleted, 0) = 0
  AND COALESCE(r.deleted, 0) = 0
ORDER BY n.due_at, n.id
"""


def deliver_pending(
    conn: sqlite3.Connection, channels: Mapping[str, Channel], now: datetime
) -> None:
    """Send what is waiting. Each result is committed before the next message.

    Delivery is at-least-once: a crash between sending and committing repeats
    one message, which is better than losing a reminder.
    """
    down: set[str] = set()
    for row in conn.execute(_PENDING, (utc_text(now),)).fetchall():
        kind = str(row["device_kind"])
        channel = channels.get(kind)
        if channel is None or kind in down:
            continue
        notification = Notification(
            id=row["id"],
            kind=row["kind"],
            text=row["text"],
            event_id=row["event_id"],
            reminder_id=row["reminder_id"],
            buttons=tuple(Button(**item) for item in json.loads(row["buttons"])),
        )
        external_id = error = None
        try:
            external_id = channel.send(notification)
        except ChannelDown as exc:
            logger.warning("%s is unavailable, will retry: %s", kind, exc)
            down.add(kind)
            continue
        except MessageRejected as exc:
            logger.error("%s refused notification %s: %s", kind, row["id"], exc)
            error = str(exc)
        with conn:
            conn.execute(
                "INSERT INTO deliveries "
                "(notification_id, device_id, settled_at, external_id, error) "
                "VALUES (?, ?, ?, ?, ?)",
                (row["id"], row["device_id"], utc_text(now), external_id, error),
            )
