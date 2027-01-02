"""A choice offered together with a message, whatever channel shows it."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

ItemKind = Literal["event", "reminder"]


@dataclass(frozen=True)
class Button:
    label: str
    action: str  # "<handler>:<arguments>"; Telegram allows 64 bytes


def item_buttons(
    kind: ItemKind, item_id: int, moment: datetime
) -> tuple[Button, Button, Button]:
    """Done / move / cancel under a reminder (scenario 4 of decision C5).

    "Move" carries the time the message was about. If the item has moved since,
    an old button must not move it again.
    """
    return (
        Button("Сделал", f"{kind}:done:{item_id}"),
        Button("Перенести", f"{kind}:move:{item_id}:{stamp(moment)}"),
        Button("Отменить", f"{kind}:cancel:{item_id}"),
    )


def stamp(moment: datetime) -> int:
    return int(moment.timestamp())
