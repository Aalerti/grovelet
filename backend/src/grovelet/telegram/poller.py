"""Receive updates by long polling: no public webhook is needed."""

import logging
import sqlite3
from contextlib import closing
from threading import Event, Thread
from typing import Any

from grovelet.api.deps import Clock
from grovelet.config import Settings
from grovelet.db import connect, transaction
from grovelet.notifications import ChannelDown, MessageRejected
from grovelet.telegram.answer import Answer, Context
from grovelet.telegram.client import TelegramClient, keyboard
from grovelet.telegram.dialog import ONLY_TEXT, on_button, on_text
from grovelet.telegram.replies import on_reply
from grovelet.vault import Vault

logger = logging.getLogger(__name__)

POLL_SECONDS = 25
RETRY_SECONDS = 5
FAILED = Answer("Что-то сломалось, и я этого не сделал. Попробуй ещё раз.")


class Poller:
    def __init__(
        self, settings: Settings, vault: Vault, client: TelegramClient, clock: Clock
    ) -> None:
        self._settings = settings
        self._vault = vault
        self._client = client
        self._clock = clock
        self._stop = Event()
        # A daemon: a pending long poll must not hold up the shutdown.
        self._thread = Thread(target=self._run, name="telegram-poller", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=1)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.poll(POLL_SECONDS)
            except (ChannelDown, MessageRejected) as exc:
                logger.warning("cannot receive Telegram updates: %s", exc)
                self._stop.wait(RETRY_SECONDS)
            except Exception:
                logger.exception("the Telegram poller failed, retrying")
                self._stop.wait(RETRY_SECONDS)

    def poll(self, seconds: int = 0) -> None:
        with closing(connect(self._settings.db_path)) as conn:
            updates = self._client.call(
                "getUpdates",
                http_timeout=seconds + 10,
                offset=_load_offset(conn),
                timeout=seconds,
                allowed_updates=["message", "callback_query"],
            )
            for update in updates:
                self._process(conn, update)

    def _process(self, conn: sqlite3.Connection, update: dict[str, Any]) -> None:
        """Handle an update exactly once: its effect and offset commit together."""
        offset = int(update["update_id"]) + 1
        message: dict[str, Any] = update.get("message") or {}
        press: dict[str, Any] = update.get("callback_query") or {}
        sender = (press or message).get("from", {}).get("id")
        chat = (press.get("message") or message).get("chat", {}).get("id")
        owner = self._settings.telegram_chat_id
        if owner is None or sender != owner or chat != owner:
            if owner is None:
                logger.warning(
                    "message from chat %s; if it is you, "
                    "set GROVELET_TELEGRAM_CHAT_ID=%s",
                    chat,
                    chat,
                )
            with transaction(conn):
                _save_offset(conn, offset)
            return

        ctx = Context(conn, self._vault, self._clock(), self._settings.tz)
        try:
            with transaction(conn):
                answer = (
                    on_button(ctx, str(press.get("data", "")))
                    if press
                    else _on_message(ctx, message)
                )
                _save_offset(conn, offset)
        except Exception:
            # Skip the update, or it would fail again forever.
            logger.exception("failed to handle a Telegram update")
            answer = FAILED
            with transaction(conn):
                _save_offset(conn, offset)
        try:
            if press:
                self._answer_press(owner, press, answer)
            else:
                self._client.send_message(owner, answer.text, keyboard(answer.buttons))
        except (ChannelDown, MessageRejected) as exc:
            logger.warning("cannot answer in Telegram: %s", exc)

    def _answer_press(
        self, chat_id: int, press: dict[str, Any], answer: Answer
    ) -> None:
        message = press["message"]
        # Keep the original text and replace its buttons with the outcome.
        self._client.edit_message(
            chat_id,
            message["message_id"],
            f"{message.get('text', '')}\n\n{answer.text}".strip(),
            keyboard(answer.buttons),
        )
        # Stops the spinner. Last, because Telegram refuses it for old presses.
        self._client.call("answerCallbackQuery", callback_query_id=press["id"])


def _on_message(ctx: Context, message: dict[str, Any]) -> Answer:
    text = str(message.get("text", "")).strip()
    if not text:
        return Answer(ONLY_TEXT)
    replied_to = message.get("reply_to_message")
    if replied_to is not None:
        answer = on_reply(ctx, int(replied_to["message_id"]), text)
        if answer is not None:
            return answer
    return on_text(ctx, text)


def _load_offset(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM bot_state WHERE key = 'offset'").fetchone()
    return 0 if row is None else int(row[0])


def _save_offset(conn: sqlite3.Connection, offset: int) -> None:
    conn.execute(
        "INSERT INTO bot_state (key, value) VALUES ('offset', ?) "
        "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
        (str(offset),),
    )
