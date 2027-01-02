"""Markdown vault on disk: the source of truth for notes (decisions E1/I2).

Plain .md files in a folder tree; SQLite is only a rebuildable index.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

# Windows cannot store these, and the desktop mirror (stage 6) must work there.
_UNPORTABLE = re.compile(r'[\x00-\x1f<>:"|?*\\]|[ .]$')
_MAX_NAME_BYTES = 200
_MAX_PATH_BYTES = 1000


class VaultError(Exception):
    """Invalid vault path or missing note."""


class NoteNotFound(VaultError):
    pass


class NoteExists(VaultError):
    pass


class Vault:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def list_notes(self) -> list[str]:
        return sorted(
            str(path.relative_to(self.root))
            for path in self.root.rglob("*.md")
            if not path.is_symlink()
            and path.is_file()
            and not _is_hidden(path.relative_to(self.root))
        )

    def has_note(self, rel: str) -> bool:
        return self._resolve(rel).is_file()

    def read_note(self, rel: str) -> str:
        path = self._resolve(rel)
        if not path.is_file():
            raise NoteNotFound(f"note not found: {rel}")
        # newline="" keeps CRLF intact, so the text matches what was written.
        with path.open(encoding="utf-8", newline="") as handle:
            return handle.read()

    def write_note(self, rel: str, content: str, *, overwrite: bool = False) -> None:
        """Write a new note unless the caller explicitly allows replacement."""
        path = self._resolve(rel)
        if not path.exists():
            self._prepare_target(rel, path)
        # Atomic replace: a crash mid-write must not corrupt the source of truth.
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
            if overwrite:
                os.replace(tmp, path)
            else:
                # The destination must still be free when the write is committed.
                try:
                    os.link(tmp, path)
                except FileExistsError as exc:
                    raise NoteExists(f"note already exists: {rel}") from exc
        finally:
            Path(tmp).unlink(missing_ok=True)

    def delete_note(self, rel: str) -> None:
        path = self._resolve(rel)
        if not path.is_file():
            raise NoteNotFound(f"note not found: {rel}")
        path.unlink()

    def move_note(self, source: str, target: str) -> None:
        old, new = self._resolve(source), self._resolve(target)
        if not old.is_file():
            raise NoteNotFound(f"note not found: {source}")
        self._prepare_target(target, new)
        try:
            os.link(old, new)  # unlike rename, never replaces an existing note
        except FileExistsError as exc:
            raise NoteExists(f"note already exists: {target}") from exc
        old.unlink()

    def _prepare_target(self, rel: str, path: Path) -> None:
        for part in Path(rel).parts:
            if _UNPORTABLE.search(part):
                raise VaultError(f"name is not portable across systems: {part!r}")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except (FileExistsError, NotADirectoryError) as exc:
            raise VaultError(f"a parent of {rel} is a file") from exc

    def _resolve(self, rel: str) -> Path:
        if not rel.endswith(".md"):
            raise VaultError(f"not a markdown note: {rel}")
        if (
            "\0" in rel
            or len(rel.encode("utf-8", "replace")) > _MAX_PATH_BYTES
            or any(
                len(part.encode("utf-8", "replace")) > _MAX_NAME_BYTES
                for part in rel.split("/")
            )
        ):
            raise VaultError("invalid or too long note path")
        path = (self.root / rel).resolve()
        if not path.is_relative_to(self.root):
            raise VaultError(f"path escapes vault: {rel}")
        # One file, one name: "a//b.md" or "./b.md" would be indexed twice.
        if str(path.relative_to(self.root)) != rel or _is_hidden(Path(rel)):
            raise VaultError(f"not a canonical note path: {rel}")
        return path


def _is_hidden(rel: Path) -> bool:
    return any(part.startswith(".") for part in rel.parts)
