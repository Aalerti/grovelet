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
            result = {"message_id": 100 + len(self.calls)}
        return httpx.Response(200, json={"ok": True, "result": result})

    @property
    def texts(self) -> list[str]:
        return [params["text"] for method, params in self.calls if "text" in params]
