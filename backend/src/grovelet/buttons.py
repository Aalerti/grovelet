"""A choice offered together with a message, whatever channel shows it."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Button:
    label: str
    action: str  # "<handler>:<arguments>"; Telegram allows 64 bytes
