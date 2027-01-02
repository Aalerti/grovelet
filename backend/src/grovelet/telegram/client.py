"""Minimal Telegram Bot API client: only the calls Grovelet needs."""

import logging
from collections.abc import Iterable
from typing import Any

import httpx

from grovelet.buttons import Button
from grovelet.config import Settings
from grovelet.notifications import ChannelDown, MessageRejected

# httpx logs request URLs at INFO, and a bot URL contains the secret token.
logging.getLogger("httpx").setLevel(logging.WARNING)

MAX_TEXT_UNITS = 4096


class TelegramClient:
    def __init__(self, token: str, http: httpx.Client) -> None:
        self._base = f"https://api.telegram.org/bot{token}"
        self._http = http

    def call(self, method: str, *, http_timeout: float = 10, **params: Any) -> Any:
        """Call a Bot API method and return its `result`."""
        try:
            response = self._http.post(
                f"{self._base}/{method}", json=params, timeout=http_timeout
            )
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            # `from None`: the original error carries the URL with the token.
            raise ChannelDown(f"{method}: {type(exc).__name__}") from None
        if isinstance(body, dict) and body.get("ok") is True:
            return body.get("result")
        reason = body.get("description") if isinstance(body, dict) else None
        message = f"{method}: {response.status_code} {reason}"
        # Only 400 is about the message itself. A bad token, a blocked bot, a rate
        # limit or a Telegram failure can pass, so the message should wait.
        if response.status_code == httpx.codes.BAD_REQUEST:
            raise MessageRejected(message)
        raise ChannelDown(message)

    def send_message(
        self, chat_id: int, text: str, reply_markup: dict[str, Any] | None = None
    ) -> int:
        """Send plain text, so nothing in a title is parsed as formatting."""
        params: dict[str, Any] = {"chat_id": chat_id, "text": clip(text)}
        if reply_markup is not None:
            params["reply_markup"] = reply_markup
        return int(self.call("sendMessage", **params)["message_id"])

    def edit_message(
        self, chat_id: int, message_id: int, text: str, reply_markup: dict[str, Any]
    ) -> None:
        self.call(
            "editMessageText",
            chat_id=chat_id,
            message_id=message_id,
            text=clip(text),
            reply_markup=reply_markup,
        )

    def close(self) -> None:
        self._http.close()


def keyboard(buttons: Iterable[Button]) -> dict[str, Any]:
    """One button per row: labels stay readable on a phone."""
    rows = [[{"text": b.label, "callback_data": b.action}] for b in buttons]
    return {"inline_keyboard": rows}


def clip(text: str) -> str:
    """Telegram counts UTF-16 units: most emoji take two."""
    raw = text.encode("utf-16-le")
    if len(raw) <= MAX_TEXT_UNITS * 2:
        return text
    return raw[: (MAX_TEXT_UNITS - 1) * 2].decode("utf-16-le", "ignore") + "…"


def open_telegram(settings: Settings) -> TelegramClient | None:
    token = settings.telegram_token.get_secret_value()
    if not token:
        return None
    return TelegramClient(token, httpx.Client(proxy=settings.http_proxy or None))
