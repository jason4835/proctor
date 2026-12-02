from pathlib import Path

import pytest

from src.paths import read_under_root


def test_reads_nested_file(tmp_path: Path) -> None:
    root = tmp_path / "root"
    nested = root / "docs"
    nested.mkdir(parents=True)
    (nested / "note.txt").write_text("hello", encoding="utf-8")
    assert read_under_root(str(root), "docs/note.txt") == "hello"


def test_rejects_parent_escape(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    (tmp_path / "secret.txt").write_text("nope", encoding="utf-8")
    with pytest.raises(ValueError):
        read_under_root(str(root), "../secret.txt")


def test_rejects_absolute_path(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("nope", encoding="utf-8")
    with pytest.raises(ValueError):
        read_under_root(str(root), str(outside))


def test_rejects_symlink_escape(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("nope", encoding="utf-8")
    (root / "link.txt").symlink_to(outside)
    with pytest.raises(ValueError):
        read_under_root(str(root), "link.txt")
