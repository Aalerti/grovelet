"""Daily notes: one Markdown file per day, filled section by section."""

import re
import sqlite3
from datetime import date

from grovelet.db import content_hash
from grovelet.notes import Note, get_note, save_note
from grovelet.vault import Vault

_ANY_HEADING = re.compile(r"^#{1,2}\s", re.MULTILINE)


def daily_path(day: date) -> str:
    return f"daily/{day.isoformat()}.md"


def ensure_daily(conn: sqlite3.Connection, vault: Vault, day: date) -> Note:
    path = daily_path(day)
    if vault.has_note(path):
        return get_note(vault, path)
    return save_note(conn, vault, path, f"# {day.isoformat()}\n", base_hash=None)


def append_to_note(
    conn: sqlite3.Connection, vault: Vault, path: str, heading: str, text: str
) -> Note:
    content = vault.read_note(path)
    return save_note(
        conn,
        vault,
        path,
        append_section(content, heading, text),
        base_hash=content_hash(content),
    )


def append_section(content: str, heading: str, text: str) -> str:
    """Add text at the end of the `## heading` section, creating it if needed."""
    text = text.strip()
    found = re.search(rf"^## {re.escape(heading)}[ \t]*\r?$", content, re.MULTILINE)
    if found is None:
        before = content.rstrip()
        return f"{before}\n\n## {heading}\n\n{text}\n".lstrip("\n")
    following = _ANY_HEADING.search(content, found.end())
    end = following.start() if following else len(content)
    before, after = content[:end].rstrip(), content[end:]
    return f"{before}\n\n{text}\n" + (f"\n{after}" if after else "")
