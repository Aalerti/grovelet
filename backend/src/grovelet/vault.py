"""Markdown vault on disk: the source of truth for notes (decisions E1/I2).

Plain .md files in a folder tree; SQLite is only a rebuildable index.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


class VaultError(Exception):
    """Invalid vault path or missing note."""


class Vault:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def list_notes(self) -> list[str]:
        return sorted(str(path.relative_to(self.root)) for path in self.root.rglob("*.md"))

    def read_note(self, rel: str) -> str:
        path = self._resolve(rel)
        if not path.is_file():
            raise VaultError(f"note not found: {rel}")
        return path.read_text(encoding="utf-8")

    def write_note(self, rel: str, content: str) -> None:
        path = self._resolve(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic replace: a crash mid-write must not corrupt the source of truth.
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(content)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def delete_note(self, rel: str) -> None:
        path = self._resolve(rel)
        if not path.is_file():
            raise VaultError(f"note not found: {rel}")
        path.unlink()

    def _resolve(self, rel: str) -> Path:
        if not rel.endswith(".md"):
            raise VaultError(f"not a markdown note: {rel}")
        path = (self.root / rel).resolve()
        if not path.is_relative_to(self.root):
            raise VaultError(f"path escapes vault: {rel}")
        return path
