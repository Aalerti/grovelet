"""SQLite index over the vault + calendar storage (rebuildable, decision E1).

Files stay the source of truth; everything here can be rebuilt from them.
"""

from __future__ import annotations

import hashlib
import logging
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from grovelet.vault import Vault

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    path TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    mtime REAL NOT NULL,
    content_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS links (
    src TEXT NOT NULL,
    dst TEXT NOT NULL,
    PRIMARY KEY (src, dst)
);
CREATE TABLE IF NOT EXISTS tags (
    note TEXT NOT NULL,
    tag TEXT NOT NULL,
    PRIMARY KEY (note, tag)
);
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5 (path, title, body);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    starts_at TEXT NOT NULL,
    ends_at TEXT,
    remind_minutes INTEGER NOT NULL DEFAULT 15,
    version INTEGER NOT NULL DEFAULT 1,
    deleted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

# Applied in order, exactly once. PRAGMA user_version stores how many have run.
# Never edit a released entry: append a new one instead.
MIGRATIONS: tuple[str, ...] = (
    SCHEMA,
    """
    CREATE TABLE attachments (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        media_type TEXT NOT NULL,
        size INTEGER NOT NULL,
        created_at TEXT NOT NULL
    );
    """,
    # A global ID: survives .ics round trips, later lets offline clients name events.
    """
    ALTER TABLE events ADD COLUMN uid TEXT NOT NULL DEFAULT '';
    UPDATE events SET uid = lower(hex(randomblob(16)));
    CREATE UNIQUE INDEX events_uid ON events (uid);
    """,
    """
    CREATE TABLE event_notes (
        event_id INTEGER NOT NULL REFERENCES events (id),
        note_path TEXT NOT NULL,
        PRIMARY KEY (event_id, note_path)
    );
    """,
    """
    CREATE TABLE reminders (
        id INTEGER PRIMARY KEY,
        uid TEXT NOT NULL UNIQUE,
        text TEXT NOT NULL,
        due_at TEXT NOT NULL,
        done INTEGER NOT NULL DEFAULT 0,
        version INTEGER NOT NULL DEFAULT 1,
        deleted INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE cron_rules (
        id INTEGER PRIMARY KEY,
        text TEXT NOT NULL,
        cron TEXT NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE devices (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('telegram', 'android', 'desktop')),
        enabled INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL
    );
    INSERT INTO devices (name, kind, created_at)
    VALUES ('Telegram', 'telegram', '1970-01-01T00:00:00.000000+00:00');
    """,
    """
    CREATE TABLE notifications (
        id INTEGER PRIMARY KEY,
        key TEXT NOT NULL UNIQUE,
        kind TEXT NOT NULL,
        text TEXT NOT NULL,
        event_id INTEGER REFERENCES events (id),
        reminder_id INTEGER REFERENCES reminders (id),
        due_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    -- A row means the matter is settled: sent, or refused for good.
    CREATE TABLE deliveries (
        notification_id INTEGER NOT NULL REFERENCES notifications (id),
        device_id INTEGER NOT NULL REFERENCES devices (id) ON DELETE CASCADE,
        settled_at TEXT NOT NULL,
        external_id TEXT,
        error TEXT,
        PRIMARY KEY (notification_id, device_id)
    );
    """,
    """
    CREATE TABLE bot_state (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    CREATE TABLE capture_drafts (
        id INTEGER PRIMARY KEY,
        title TEXT NOT NULL,
        starts_at TEXT NOT NULL
    );
    """,
    """
    ALTER TABLE events ADD COLUMN done INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE notifications ADD COLUMN buttons TEXT NOT NULL DEFAULT '[]';
    """,
    """
    CREATE TABLE sync_state (epoch TEXT NOT NULL);
    INSERT INTO sync_state VALUES (lower(hex(randomblob(16))));

    -- The latest change of every entity. AUTOINCREMENT never reuses a number.
    CREATE TABLE changes (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        entity TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        deleted INTEGER NOT NULL,
        content_hash TEXT,
        UNIQUE (entity, entity_id)
    );
    INSERT INTO changes (entity, entity_id, deleted)
        SELECT 'event', uid, deleted FROM events ORDER BY id;
    INSERT INTO changes (entity, entity_id, deleted)
        SELECT 'reminder', uid, deleted FROM reminders ORDER BY id;
    INSERT INTO changes (entity, entity_id, deleted)
        SELECT 'attachment', id, 0 FROM attachments ORDER BY created_at, id;

    -- Triggers, so that no code path can forget to log a change.
    CREATE TRIGGER log_event_insert AFTER INSERT ON events BEGIN
        INSERT INTO changes (entity, entity_id, deleted)
        VALUES ('event', NEW.uid, NEW.deleted);
    END;
    CREATE TRIGGER log_event_update AFTER UPDATE ON events BEGIN
        DELETE FROM changes WHERE entity = 'event' AND entity_id = NEW.uid;
        INSERT INTO changes (entity, entity_id, deleted)
        VALUES ('event', NEW.uid, NEW.deleted);
    END;
    CREATE TRIGGER log_reminder_insert AFTER INSERT ON reminders BEGIN
        INSERT INTO changes (entity, entity_id, deleted)
        VALUES ('reminder', NEW.uid, NEW.deleted);
    END;
    CREATE TRIGGER log_reminder_update AFTER UPDATE ON reminders BEGIN
        DELETE FROM changes WHERE entity = 'reminder' AND entity_id = NEW.uid;
        INSERT INTO changes (entity, entity_id, deleted)
        VALUES ('reminder', NEW.uid, NEW.deleted);
    END;
    CREATE TRIGGER log_attachment_insert AFTER INSERT ON attachments BEGIN
        INSERT INTO changes (entity, entity_id, deleted)
        VALUES ('attachment', NEW.id, 0);
    END;
    """,
    """
    -- Results of client operations: a repeated operation gets the same answer.
    CREATE TABLE sync_operations (
        op_id TEXT PRIMARY KEY,
        result TEXT NOT NULL
    );
    """,
)

WIKI_LINK = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]")
TAG = re.compile(r"(?:^|\s)#([\w/-]+)")
HEADING = re.compile(r"^#\s+(.+)$", re.MULTILINE)


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # A FastAPI request may hop between worker threads, but it uses its own
    # connection sequentially, so the same-thread check would only misfire.
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    done = int(conn.execute("PRAGMA user_version").fetchone()[0])
    for number, script in enumerate(MIGRATIONS[done:], start=done + 1):
        try:
            conn.executescript(
                f"BEGIN IMMEDIATE; {script}; PRAGMA user_version = {number}; COMMIT;"
            )
        except sqlite3.Error:
            if conn.in_transaction:
                conn.rollback()
            raise


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[None]:
    """Take the write lock up front, commit on success, roll back on error.

    SQLite allows one writer, so this also serializes vault file changes.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.rollback()
        raise
    conn.commit()


def note_title(rel: str, content: str) -> str:
    heading = HEADING.search(content)
    if heading:
        return heading.group(1).strip()
    return Path(rel).stem


def link_targets(content: str) -> list[str]:
    """[[note#heading|alias]] points at the note; same-note [[#heading]] is skipped."""
    targets = (
        match.group(1).split("#", 1)[0].strip() for match in WIKI_LINK.finditer(content)
    )
    return [target for target in targets if target]


def content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def index_note(conn: sqlite3.Connection, rel: str, content: str, mtime: float) -> None:
    conn.execute(
        "INSERT INTO notes (path, title, mtime, content_hash) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(path) DO UPDATE SET "
        "title = excluded.title, mtime = excluded.mtime, "
        "content_hash = excluded.content_hash",
        (rel, note_title(rel, content), mtime, content_hash(content)),
    )
    conn.execute("DELETE FROM links WHERE src = ?", (rel,))
    conn.executemany(
        "INSERT OR IGNORE INTO links (src, dst) VALUES (?, ?)",
        [(rel, target) for target in link_targets(content)],
    )
    conn.execute("DELETE FROM tags WHERE note = ?", (rel,))
    conn.executemany(
        "INSERT OR IGNORE INTO tags (note, tag) VALUES (?, ?)",
        [(rel, match.group(1)) for match in TAG.finditer(content)],
    )
    conn.execute("DELETE FROM notes_fts WHERE path = ?", (rel,))
    conn.execute(
        "INSERT INTO notes_fts (path, title, body) VALUES (?, ?, ?)",
        (rel, note_title(rel, content), content),
    )


def unindex_note(conn: sqlite3.Connection, rel: str) -> None:
    conn.execute("DELETE FROM notes WHERE path = ?", (rel,))
    conn.execute("DELETE FROM links WHERE src = ?", (rel,))
    conn.execute("DELETE FROM tags WHERE note = ?", (rel,))
    conn.execute("DELETE FROM notes_fts WHERE path = ?", (rel,))


def rebuild_index(conn: sqlite3.Connection, vault: Vault) -> int:
    for table in ("notes", "links", "tags", "notes_fts"):
        conn.execute(f"DELETE FROM {table}")  # noqa: S608 - table names are constants
    count = 0
    for rel in vault.list_notes():
        try:
            content = vault.read_note(rel)
        except UnicodeDecodeError:
            # One broken file must not keep the whole service from starting.
            logger.warning("skipping note that is not valid UTF-8: %s", rel)
            continue
        mtime = (vault.root / rel).stat().st_mtime
        index_note(conn, rel, content, mtime)
        count += 1
    conn.commit()
    return count


@dataclass(frozen=True)
class SearchHit:
    path: str
    title: str
    snippet: str


def search_notes(
    conn: sqlite3.Connection, query: str, limit: int = 50
) -> list[SearchHit]:
    tokens = query.replace("\0", " ").split()  # NUL would end the FTS string
    if not tokens:
        return []
    # Prefix matching stands in for Russian morphology:
    # "стоматолог" finds "стоматологу".
    match = " ".join('"' + token.replace('"', '""') + '"*' for token in tokens)
    rows = conn.execute(
        "SELECT path, title, snippet(notes_fts, 2, '', '', '…', 16) AS snippet "
        "FROM notes_fts WHERE notes_fts MATCH ? ORDER BY rank LIMIT ?",
        (match, limit),
    )
    return [SearchHit(row["path"], row["title"], row["snippet"]) for row in rows]
