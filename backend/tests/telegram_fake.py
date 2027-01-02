"""A Telegram server double: records calls, answers like the Bot API."""

import json
from typing import Any

import httpx

from grovelet.telegram.client import TelegramClient

TOKEN = "123:secret"
OWNER = 42


class FakeTelegram:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.last_message_id = 0
        self.updates: list[dict[str, Any]] = []
        self.failure: httpx.Response | Exception | None = None
        self.client = TelegramClient(
            TOKEN, httpx.Client(transport=httpx.MockTransport(self._answer))
        )

    def _answer(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[-1]
        self.calls.append((method, json.loads(request.content)))
        if isinstance(self.failure, Exception):
            raise self.failure
        if self.failure is not None:
            return self.failure
        result: Any = True
        if method == "sendMessage":
            self.last_message_id = 100 + len(self.calls)
            result = {"message_id": self.last_message_id}
        if method == "getUpdates":
            offset = json.loads(request.content)["offset"]
            result = [item for item in self.updates if item["update_id"] >= offset]
        return httpx.Response(200, json={"ok": True, "result": result})

    @property
    def texts(self) -> list[str]:
        return [params["text"] for method, params in self.calls if "text" in params]

    def write(self, text: str, sender: int = OWNER, **extra: Any) -> None:
        """Queue a message, as if the user typed it."""
        self._push(
            message={"from": {"id": sender}, "chat": {"id": sender}, "text": text}
            | extra
        )

    def reply(self, text: str) -> None:
        """Answer the last message of the bot with a Telegram reply."""
        self.write(text, reply_to_message={"message_id": self.last_message_id})

    def press(self, action: str, sender: int = OWNER) -> None:
        """Queue a press of an inline button."""
        message = {"message_id": 7, "chat": {"id": sender}, "text": "Вопрос"}
        self._push(
            callback_query={
                "id": "press",
                "from": {"id": sender},
                "message": message,
                "data": action,
            }
        )

    def _push(self, **content: Any) -> None:
        self.updates.append({"update_id": len(self.updates) + 1, **content})

    @property
    def actions(self) -> list[str]:
        """Actions of the buttons under the last message."""
        last = [params for _, params in self.calls if "text" in params][-1]
        markup = last.get("reply_markup", {})
        rows = markup.get("inline_keyboard", [])
        return [button["callback_data"] for row in rows for button in row]
