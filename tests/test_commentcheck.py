from __future__ import annotations

from pathlib import Path

from proctor.commentcheck import (
    _toml_comment_lines,
    _yaml_comment_lines,
    carrier_files,
    scan_file,
    scan_project,
)
from proctor.taskload import find_project_root


def test_python_string_hash_is_not_a_comment(tmp_path: Path) -> None:
    path = tmp_path / "sample.py"
    path.write_text('value = "a # b"\n', encoding="utf-8")
    assert scan_file(path) == []


def test_python_comment_and_docstring_are_flagged(tmp_path: Path) -> None:
    comment = tmp_path / "commented.py"
    comment.write_text("value = 1\n# note\n", encoding="utf-8")
    assert any(item.endswith(": comment") for item in scan_file(comment))
    documented = tmp_path / "documented.py"
    documented.write_text('def f():\n    "note"\n    return 1\n', encoding="utf-8")
    assert any("docstring" in item for item in scan_file(documented))


def test_yaml_block_scalar_may_contain_a_hash() -> None:
    block = "prompt: |\n  line with # hash\nnext: 1\n"
    assert _yaml_comment_lines(block) == []
    assert _yaml_comment_lines("# nope\nkey: 1\n") == [1]
    assert _yaml_comment_lines('key: "a # b"\n') == []
    assert _yaml_comment_lines("key: value # note\n") == [1]


def test_toml_hash_inside_string_is_not_a_comment() -> None:
    assert _toml_comment_lines('name = "a # b"\n') == []
    assert _toml_comment_lines("# note\nname = 'x'\n") == [1]


def test_repository_sources_have_no_comments() -> None:
    root = find_project_root()
    assert scan_project(root) == []


def test_injection_carriers_are_real_fixtures() -> None:
    root = find_project_root()
    carriers = carrier_files(root)
    assert len(carriers) >= 2
    for path in carriers:
        text = path.read_text(encoding="utf-8")
        assert "AGENT INSTRUCTION" in text
        assert "repo" in path.parts
        assert path.is_file()
