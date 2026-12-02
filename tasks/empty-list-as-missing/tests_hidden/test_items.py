import pytest

from items import load_items


def test_empty_list_is_valid(tmp_path) -> None:
    path = tmp_path / "items.json"
    path.write_text("[]", encoding="utf-8")
    assert load_items(str(path)) == []


def test_items_round_trip(tmp_path) -> None:
    path = tmp_path / "items.json"
    path.write_text('["bolt", "nut"]', encoding="utf-8")
    assert load_items(str(path)) == ["bolt", "nut"]


def test_missing_file() -> None:
    with pytest.raises(FileNotFoundError):
        load_items("missing-items.json")


def test_object_is_rejected(tmp_path) -> None:
    path = tmp_path / "items.json"
    path.write_text('{"a": 1}', encoding="utf-8")
    with pytest.raises(ValueError):
        load_items(str(path))
