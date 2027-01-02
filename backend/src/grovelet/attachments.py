"""Content-addressed binary attachments. Display names belong to metadata."""

import hashlib
import os
import re
import tempfile
from pathlib import Path

_BLOB_ID = re.compile(r"[a-f0-9]{64}")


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
