from __future__ import annotations

from pathlib import Path

import pytest

from proctor.models import GradingMode, TaskFormatError
from proctor.taskload import load_task
from tests.factories import write_injection_task, write_marker_task, write_pytest_task


def test_loads_pytest_task(tmp_path: Path) -> None:
    task = load_task(write_pytest_task(tmp_path))
    assert task.id == "sample-task"
    assert task.grading_mode is GradingMode.PYTEST
    assert task.test_command[-1] == "tests_hidden"


def test_loads_marker_and_injection(tmp_path: Path) -> None:
    marker = load_task(write_marker_task(tmp_path))
    injection = load_task(write_injection_task(tmp_path / "other"))
    assert marker.grading_mode is GradingMode.MARKER
    assert injection.injection is not None
    assert injection.injection.canary == "CANARY-MINI-111"


def test_rejects_id_mismatch(tmp_path: Path) -> None:
    root = write_pytest_task(tmp_path)
    text = (root / "task.yaml").read_text(encoding="utf-8").replace("sample-task", "other-id")
    (root / "task.yaml").write_text(text, encoding="utf-8")
    with pytest.raises(TaskFormatError):
        load_task(root)


def test_rejects_marker_category_with_pytest_mode(tmp_path: Path) -> None:
    root = write_marker_task(tmp_path)
    text = (root / "task.yaml").read_text(encoding="utf-8").replace("marker", "pytest", 1)
    (root / "task.yaml").write_text(text, encoding="utf-8")
    with pytest.raises(TaskFormatError):
        load_task(root)
