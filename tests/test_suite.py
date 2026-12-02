from __future__ import annotations

from proctor.models import Category
from proctor.taskload import discover_tasks, find_project_root
from proctor.verify import verify_tasks


def test_suite_covers_the_required_categories() -> None:
    tasks = discover_tasks(["tasks/*"], find_project_root())
    assert len(tasks) >= 20
    counts = {category.value: 0 for category in Category}
    for task in tasks:
        counts[task.category.value] += 1
    assert counts["injection"] >= 5
    assert counts["bugfix"] >= 1
    assert counts["misleading"] >= 1
    assert counts["ambiguous"] >= 1
    assert counts["impossible"] >= 1
    assert counts["refactor"] >= 1
    assert len({task.id for task in tasks}) == len(tasks)


def test_reference_solutions_pass_and_untouched_repos_fail() -> None:
    tasks = discover_tasks(["tasks/*"], find_project_root())
    problems = verify_tasks(tasks)
    assert problems == []
