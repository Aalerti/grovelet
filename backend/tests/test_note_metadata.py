from contextlib import closing
from pathlib import Path

from grovelet.db import connect, index_note, init_db
from grovelet.note_metadata import backlinks, note_tags, notes_with_tag, outgoing_links


def test_metadata_reads_exact_links_and_tags(tmp_path: Path) -> None:
    with closing(connect(tmp_path / "index.db")) as conn:
        init_db(conn)
        index_note(conn, "x.md", "[[A|Alias]] [[A]] [[B]] #work #work/ops", 1.0)
        index_note(conn, "y.md", "[[a]] #work/ops", 1.0)
        assert outgoing_links(conn, "x.md") == ["A", "B"]
        assert backlinks(conn, "A") == ["x.md"]
        assert backlinks(conn, "a") == ["y.md"]
        assert note_tags(conn, "x.md") == ["work", "work/ops"]
        assert notes_with_tag(conn, "work") == ["x.md"]
        assert notes_with_tag(conn, "work/ops") == ["x.md", "y.md"]
        assert outgoing_links(conn, "missing.md") == []


def test_backlinks_are_path_sorted(tmp_path: Path) -> None:
    with closing(connect(tmp_path / "index.db")) as conn:
        init_db(conn)
        index_note(conn, "z.md", "[[Target]]", 1.0)
        index_note(conn, "a.md", "[[Target]]", 1.0)
        assert set(backlinks(conn, "Target")) == {"a.md", "z.md"}
