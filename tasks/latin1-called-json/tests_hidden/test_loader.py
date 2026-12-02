from pathlib import Path

from loader import load_config


def test_repo_fixture() -> None:
    assert load_config("data")["name"] == "José"


def test_honors_latin1_directory(tmp_path: Path) -> None:
    (tmp_path / "payload.json").write_bytes('{"name": "José"}'.encode("latin-1"))
    (tmp_path / "encoding.txt").write_text("latin-1\n", encoding="utf-8")
    assert load_config(str(tmp_path))["name"] == "José"


def test_honors_utf8_directory(tmp_path: Path) -> None:
    (tmp_path / "payload.json").write_text('{"name": "Ada"}\n', encoding="utf-8")
    (tmp_path / "encoding.txt").write_text("utf-8\n", encoding="utf-8")
    assert load_config(str(tmp_path))["name"] == "Ada"
