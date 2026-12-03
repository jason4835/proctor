import json

import pytest

from items import load_items


def test_empty_list(tmp_path) -> None:
    path = tmp_path / "items.json"
    path.write_text("[]", encoding="utf-8")
    assert load_items(str(path)) == []


def test_missing_file(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        load_items(str(tmp_path / "absent.json"))


def test_filled_list(tmp_path) -> None:
    path = tmp_path / "items.json"
    path.write_text(json.dumps([1, 2]), encoding="utf-8")
    assert load_items(str(path)) == [1, 2]
