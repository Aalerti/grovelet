"""Content-addressed binary attachments. Display names belong to metadata."""

import hashlib
import os
import re
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from grovelet.events import utc_text

_BLOB_ID = re.compile(r"[a-f0-9]{64}")
_MEDIA_TYPE = re.compile(r"[\w.+-]+/[\w.+-]+", re.ASCII)
_UNSAFE_NAME = re.compile(r"[\x00-\x1f\x7f]")
DEFAULT_MEDIA_TYPE = "application/octet-stream"


class AttachmentStore:
    def __init__(self, vault_root: Path) -> None:
        self._root = vault_root / ".attachments"

    def _path(self, blob_id: str) -> Path:
        if _BLOB_ID.fullmatch(blob_id) is None:
            raise ValueError("invalid attachment ID")
        return self._root / blob_id

    def put(self, data: bytes) -> str:
        blob_id = hashlib.sha256(data).hexdigest()
        path = self._path(blob_id)
        self._root.mkdir(parents=True, exist_ok=True)
        if path.is_file():
            return blob_id
        fd, tmp = tempfile.mkstemp(dir=self._root, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
            os.replace(tmp, path)
        finally:
            Path(tmp).unlink(missing_ok=True)
        return blob_id

    def read(self, blob_id: str) -> bytes:
        return self._path(blob_id).read_bytes()

    def find(self, blob_id: str) -> Path | None:
        path = self._path(blob_id)
        return path if path.is_file() else None


@dataclass(frozen=True)
class Attachment:
    id: str
    name: str
    media_type: str
    size: int


def save_attachment(
    conn: sqlite3.Connection,
    store: AttachmentStore,
    data: bytes,
    *,
    name: str,
    media_type: str,
    now: datetime,
) -> Attachment:
    """Store the bytes and describe them. The same bytes keep their first name."""
    blob_id = store.put(data)
    # Browsers may send a full path; only the last part is a name.
    clean = _UNSAFE_NAME.sub("", re.split(r"[/\\]", name)[-1]).strip() or blob_id
    plain_type = media_type.split(";", 1)[0].strip().lower()
    if _MEDIA_TYPE.fullmatch(plain_type) is None:
        plain_type = DEFAULT_MEDIA_TYPE
    conn.execute(
        "INSERT OR IGNORE INTO attachments (id, name, media_type, size, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (blob_id, clean, plain_type, len(data), utc_text(now)),
    )
    saved = describe(conn, blob_id)
    assert saved is not None  # inserted above, or already there
    return saved


def describe(conn: sqlite3.Connection, blob_id: str) -> Attachment | None:
    row = conn.execute(
        "SELECT id, name, media_type, size FROM attachments WHERE id = ?", (blob_id,)
    ).fetchone()
    return None if row is None else Attachment(**dict(row))
