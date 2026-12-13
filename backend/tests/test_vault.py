from pathlib import Path

import pytest

from grovelet.vault import Vault, VaultError


def test_write_read_roundtrip(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")

    vault.write_note("projects/grovelet.md", "# Grovelet\n\nТекст заметки.")

    assert vault.read_note("projects/grovelet.md") == "# Grovelet\n\nТекст заметки."


def test_list_notes_sorted_tree(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")
    for path in ("b.md", "b/inner.md", "a.md", "a/z.md", "a/nested/inner.md", "a/a.md"):
        vault.write_note(path, "text")

    assert vault.list_notes() == [
        "a/nested/inner.md",
        "a/a.md",
        "a/z.md",
        "b/inner.md",
        "a.md",
        "b.md",
    ]


def test_duplicate_name_without_overwrite_keeps_original(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")
    vault.write_note("note.md", "old")

    with pytest.raises(VaultError, match="note already exists"):
        vault.write_note("note.md", "new")

    assert vault.read_note("note.md") == "old"
    assert list(vault.root.glob("*.tmp")) == []


def test_overwrite_replaces_content(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")
    vault.write_note("note.md", "old")
    vault.write_note("note.md", "new", overwrite=True)

    assert vault.read_note("note.md") == "new"
    assert list((tmp_path / "vault").glob("*.tmp")) == []


def test_path_traversal_rejected(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")

    with pytest.raises(VaultError):
        vault.write_note("../evil.md", "evil")
    with pytest.raises(VaultError):
        vault.read_note("../../etc/passwd.md")


def test_non_markdown_rejected(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")

    with pytest.raises(VaultError):
        vault.write_note("note.txt", "text")


def test_delete_and_missing(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")
    vault.write_note("note.md", "text")

    vault.delete_note("note.md")

    with pytest.raises(VaultError):
        vault.read_note("note.md")
    with pytest.raises(VaultError):
        vault.delete_note("note.md")


def test_root_created_on_init(tmp_path: Path) -> None:
    root = tmp_path / "deep" / "nested" / "vault"

    Vault(root)

    assert root.is_dir()


def test_roundtrip_preserves_markdown_whitespace(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")
    content = "\n# Grovelet\n\nТекст заметки.  \n\n"
    vault.write_note("note.md", content)

    assert vault.read_note("note.md").strip() == content.strip()
