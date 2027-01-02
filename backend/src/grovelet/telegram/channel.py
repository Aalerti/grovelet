"""Deliver notifications from the outbox to the owner's chat."""

from grovelet.notifications import Notification
from grovelet.telegram.client import TelegramClient, keyboard


class TelegramChannel:
    def __init__(self, client: TelegramClient, chat_id: int) -> None:
        self._client = client
        self._chat_id = chat_id

    def send(self, notification: Notification) -> str:
        markup = keyboard(notification.buttons)
        message_id = self._client.send_message(self._chat_id, notification.text, markup)
        return str(message_id)
