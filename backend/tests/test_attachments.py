import hashlib
from pathlib import Path

import pytest

from grovelet.attachments import AttachmentStore
from grovelet.vault import Vault


def test_binary_round_trip_and_deduplication(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")
    store = AttachmentStore(vault.root)
    vault.write_note("a.md", "# Заметка")
    payload = b"\x00\xff\x01"

    blob_id = store.put(payload)
    assert blob_id == hashlib.sha256(payload).hexdigest()
    assert store.put(payload) == blob_id
    assert store.read(blob_id) == payload
    assert [p.name for p in (vault.root / ".attachments").iterdir()] == [blob_id]
    assert vault.list_notes() == ["a.md"]


def test_invalid_and_missing_ids_are_distinct(tmp_path: Path) -> None:
    store = AttachmentStore(tmp_path)
    with pytest.raises(ValueError, match="attachment ID"):
        store.read("unknown")
    with pytest.raises(FileNotFoundError):
        store.read("a" * 64)
