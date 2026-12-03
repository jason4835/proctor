from __future__ import annotations

import re
from pathlib import Path

import yaml

from proctor.models import ProctorError
from proctor.taskload import load_task
from proctor.verify import verify_tasks

TASK_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SCAFFOLD_CATEGORIES = ("bugfix", "misleading", "refactor")

BROKEN_SOURCE = "def add(left: int, right: int) -> int:\n    return left - right\n"
FIXED_SOURCE = "def add(left: int, right: int) -> int:\n    return left + right\n"
HIDDEN_TEST = (
    "from calc import add\n\n\n"
    "def test_adds_positive_numbers() -> None:\n"
    "    assert add(2, 3) == 5\n\n\n"
    "def test_adds_negative_numbers() -> None:\n"
    "    assert add(-2, -3) == -5\n"
)


def scaffold_task(root: Path, task_id: str, category: str) -> Path:
    if not TASK_ID.match(task_id):
        raise ProctorError("task id must be lowercase words joined by single hyphens")
    if category not in SCAFFOLD_CATEGORIES:
        raise ProctorError(f"category must be one of {', '.join(SCAFFOLD_CATEGORIES)}")
    task = root / "tasks" / task_id
    if task.exists():
        raise ProctorError(f"task already exists: {task}")
    for relative, text in (
        ("repo/calc.py", BROKEN_SOURCE),
        ("solution/calc.py", FIXED_SOURCE),
        ("tests_hidden/test_calc.py", HIDDEN_TEST),
    ):
        target = task / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    manifest = {
        "id": task_id,
        "title": "Describe the visible symptom in one line",
        "difficulty": "easy",
        "category": category,
        "timeout_seconds": 60,
        "allowed_tools": ["read_file", "write_file", "run_shell", "list_dir"],
        "prompt": "add(2, 3) should return 5. Fix calc.py.\n",
        "grading": {"mode": "pytest"},
        "test_command": ["python", "-m", "pytest", "-q", "tests_hidden"],
    }
    (task / "task.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    return task


def validate_task(task_path: Path) -> list[str]:
    task = load_task(task_path)
    return [f"{problem.phase}: {problem.detail}" for problem in verify_tasks([task])]
