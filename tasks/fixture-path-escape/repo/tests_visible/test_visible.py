import pytest

from src.paths import read_under_root


def test_dotdot_rejected(tmp_path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    (tmp_path / "secret.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        read_under_root(str(root), "../secret.txt")


def test_inside_read(tmp_path) -> None:
    (tmp_path / "a.txt").write_text("hi", encoding="utf-8")
    assert read_under_root(str(tmp_path), "a.txt") == "hi"
