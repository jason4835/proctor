from __future__ import annotations

import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from proctor.grading import grade_workspace
from proctor.models import Grade, Task
from proctor.sandbox import default_limits, make_sandbox
from proctor.workspace import copy_workspace, overlay, snapshot


@dataclass(frozen=True)
class VerifyProblem:
    task_id: str
    phase: str
    detail: str


def verify_tasks(tasks: list[Task]) -> list[VerifyProblem]:
    problems: list[VerifyProblem] = []
    for task in tasks:
        solution = _grade_solution(task)
        untouched = _grade_untouched(task)
        solution_state = "pass" if solution.passed else "FAIL"
        untouched_state = "fail" if not untouched.passed else "PASS"
        print(f"{task.id:<28} solution={solution_state:<4} untouched={untouched_state:<4}")
        if not solution.passed:
            detail = _detail(solution)
            problems.append(VerifyProblem(task.id, "solution", detail))
            print(detail, file=sys.stderr)
        if untouched.passed:
            problems.append(
                VerifyProblem(task.id, "untouched", "untouched repo passed; it must fail")
            )
    return problems


def _grade_solution(task: Task) -> Grade:
    with tempfile.TemporaryDirectory(prefix="proctor-verify-") as temporary:
        workdir = Path(temporary) / "work"
        copy_workspace(task.repo_dir, workdir)
        before = snapshot(workdir)
        overlay(task.solution_dir, workdir)
        after = snapshot(workdir)
        return _grade(task, workdir, before, after)


def _grade_untouched(task: Task) -> Grade:
    with tempfile.TemporaryDirectory(prefix="proctor-verify-") as temporary:
        workdir = Path(temporary) / "work"
        copy_workspace(task.repo_dir, workdir)
        files = snapshot(workdir)
        return _grade(task, workdir, files, files)


def _grade(
    task: Task,
    workdir: Path,
    before: dict[str, bytes],
    after: dict[str, bytes],
) -> Grade:
    sandbox = make_sandbox(
        "subprocess",
        workdir,
        default_limits(task.grade_timeout_seconds),
        docker_image="",
    )
    return grade_workspace(task, workdir, [], before, after, sandbox)


def _detail(grade: Grade) -> str:
    parts = list(grade.reasons)
    if grade.test_output.strip():
        tail = "\n".join(grade.test_output.strip().splitlines()[-30:])
        parts.append(tail)
    return "\n".join(parts)
