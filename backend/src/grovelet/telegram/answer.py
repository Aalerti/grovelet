"""Types shared by the handlers of bot messages and buttons."""

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from grovelet.buttons import Button
from grovelet.vault import Vault

ALREADY_DONE = "Это уже обработано."


@dataclass(frozen=True)
class Answer:
    text: str
    buttons: tuple[Button, ...] = ()


@dataclass(frozen=True)
class Context:
    conn: sqlite3.Connection
    vault: Vault
    now: datetime
    home: ZoneInfo
