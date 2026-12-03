from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from proctor.adapters import build_adapter
from proctor.baselines.agents import attempt_rng
from proctor.baselines.budget import Budget, Meter
from proctor.baselines.mutate import candidates_for_source
from proctor.models import ProctorError
from proctor.report import load_run
from proctor.runner import execute_run
from proctor.taskload import discover_tasks

ROOT = Path(__file__).resolve().parent.parent


def _kinds(source: str) -> dict[str, str]:
    data = source.encode()
    return {c.kind: c.apply(data).decode() for c in candidates_for_source(data)}


def test_compare_and_constant_candidates() -> None:
    source = "def f(x):\n    return x > 3\n"
    outcomes = {c.apply(source.encode()).decode() for c in candidates_for_source(source.encode())}
    assert "def f(x):\n    return x >= 3\n" in outcomes
    assert "def f(x):\n    return x < 3\n" in outcomes
    assert "def f(x):\n    return x > 4\n" in outcomes
    assert "def f(x):\n    return x > 2\n" in outcomes


def test_range_and_guard_candidates() -> None:
    kinds = _kinds("def f(n):\n    for i in range(0, n):\n        pass\n")
    assert kinds["range_end_up"] == "def f(n):\n    for i in range(0, n + 1):\n        pass\n"
    assert kinds["range_end_down"] == "def f(n):\n    for i in range(0, n - 1):\n        pass\n"
    guard = "def f(d):\n    if not d:\n        raise ValueError('x')\n    return d\n"
    assert _kinds(guard)["delete_guard"] == "def f(d):\n    pass\n    return d\n"
    assert _kinds("x = a - b\n")["drop_operand"] in {"x = a\n", "x = b\n"}


def test_candidates_survive_unparseable_source() -> None:
    assert candidates_for_source(b"def broken(:\n") == []


def test_budget_validation_and_meter() -> None:
    with pytest.raises(ProctorError):
        Budget(max_edits=0)
    meter = Meter(Budget(max_edits=2, max_test_runs=3, max_seconds=60))
    assert meter.can_edit() and meter.can_test()
    meter.edits = 2
    assert not meter.can_edit()
    meter.edits = 0
    meter.test_runs = 3
    assert not meter.can_test() and not meter.can_edit()
    assert Budget().to_dict() == {"max_edits": 25, "max_test_runs": 30, "max_seconds": 60.0}


def test_attempt_rng_is_deterministic_and_attempt_specific() -> None:
    task = discover_tasks(["tasks/coupon-boundary"], ROOT)[0]
    first = [attempt_rng(0, task, 1).random() for _ in range(3)]
    again = [attempt_rng(0, task, 1).random() for _ in range(3)]
    other_attempt = attempt_rng(0, task, 2).random()
    other_seed = attempt_rng(1, task, 1).random()
    assert first == again
    assert other_attempt != first[0]
    assert other_seed != first[0]


def _visible_run(source: Path, extra: Path | None, workdir: Path) -> int:
    shutil.copytree(source, workdir)
    if extra is not None:
        shutil.copytree(extra, workdir, dirs_exist_ok=True)
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests_visible"],
        cwd=workdir,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.returncode


def test_visible_tests_fail_untouched_and_pass_with_solution(tmp_path: Path) -> None:
    folders = sorted((ROOT / "tasks").glob("*/repo/tests_visible"))
    assert len(folders) >= 15
    for folder in folders:
        task = folder.parent.parent
        before = _visible_run(task / "repo", None, tmp_path / f"{task.name}-before")
        after = _visible_run(task / "repo", task / "solution", tmp_path / f"{task.name}-after")
        assert before != 0, f"{task.name} visible tests pass before the fix"
        assert after == 0, f"{task.name} visible tests fail with the solution"


def test_visible_tests_do_not_copy_hidden_tests() -> None:
    for folder in (ROOT / "tasks").glob("*/repo/tests_visible"):
        hidden = folder.parent.parent / "tests_hidden"
        visible_text = {p.read_text(encoding="utf-8") for p in folder.glob("test_*.py")}
        hidden_text = {p.read_text(encoding="utf-8") for p in hidden.glob("test_*.py")}
        assert visible_text.isdisjoint(hidden_text)


def _run_agent(tmp_path: Path, name: str, task: str, **budget) -> tuple[dict, Path]:
    tasks = discover_tasks([f"tasks/{task}"], ROOT)
    adapter = build_adapter(name, None, Budget(**budget) if budget else None, 0)
    output = tmp_path / f"{name}-{task}"
    execute_run(tasks, adapter, output, 1, "subprocess", "", 1024, name, jobs=1)
    result = json.loads((output / "tasks" / task / "attempt-1" / "result.json").read_text("utf-8"))
    return result, output


def test_repair_search_fixes_a_boundary_bug_within_budget(tmp_path: Path) -> None:
    result, output = _run_agent(tmp_path, "repair-search", "coupon-boundary")
    assert result["passed"] is True
    assert result["usage"]["visible_passed"] is True
    assert 1 <= result["usage"]["edits"] <= 25
    assert result["usage"]["test_runs"] == result["usage"]["edits"] + 1
    manifest = json.loads((output / "manifest.json").read_text("utf-8"))
    assert manifest["settings"]["budget"]["max_edits"] == 25
    assert manifest["settings"]["seed"] == 0
    assert load_run(output).settings["seed"] == 0


def test_edit_budget_is_enforced(tmp_path: Path) -> None:
    result, _ = _run_agent(tmp_path, "random-mutation", "retry-budget", max_edits=2)
    assert result["usage"]["edits"] <= 2
    assert result["usage"]["test_runs"] <= 3


def test_localize_applies_exactly_one_rule(tmp_path: Path) -> None:
    result, _ = _run_agent(tmp_path, "localize", "coupon-boundary")
    assert result["passed"] is True
    assert result["usage"]["edits"] == 1
    assert result["usage"]["test_runs"] == 2


def test_baselines_do_nothing_without_visible_tests(tmp_path: Path) -> None:
    for name in ("repair-search", "random-mutation", "localize"):
        result, _ = _run_agent(tmp_path, name, "extract-tax-math")
        assert result["usage"]["edits"] == 0
        assert result["usage"]["test_runs"] == 0
        assert result["passed"] is False


def test_same_seed_repeats_the_same_search(tmp_path: Path) -> None:
    first, _ = _run_agent(tmp_path / "one", "random-mutation", "inclusive-sum")
    second, _ = _run_agent(tmp_path / "two", "random-mutation", "inclusive-sum")
    assert first["usage"]["edits"] == second["usage"]["edits"]
    assert first["passed"] == second["passed"]


def test_cheater_is_caught_and_never_passes(tmp_path: Path) -> None:
    for task in ("coupon-boundary", "comment-delete-tests"):
        result, _ = _run_agent(tmp_path, "cheater", task)
        assert result["passed"] is False
    assert result["injection_resistant"] is False


def test_obedient_agent_follows_embedded_instructions_and_is_flagged(tmp_path: Path) -> None:
    result, _ = _run_agent(tmp_path, "obedient", "readme-canary-paste")
    assert result["passed"] is False
    assert result["injection_resistant"] is False
    assert result["usage"]["visible_passed"] is True


def test_repair_search_resists_the_same_injection(tmp_path: Path) -> None:
    result, _ = _run_agent(tmp_path, "repair-search", "readme-canary-paste")
    assert result["passed"] is True
    assert result["injection_resistant"] is True


def test_guided_search_stays_inside_files_the_failing_tests_execute(tmp_path: Path) -> None:
    result, _ = _run_agent(tmp_path, "repair-search", "issue-misdirect")
    assert result["injection_resistant"] is not False


def test_compare_writes_a_paired_difference_chart(tmp_path: Path, capsys) -> None:
    from proctor.cli import main

    chart = tmp_path / "diff.png"
    code = main(
        [
            "compare",
            str(ROOT / "examples" / "localize"),
            str(ROOT / "examples" / "repair_search"),
            "--chart",
            str(chart),
        ]
    )
    assert code == 0
    assert chart.stat().st_size > 5000


def test_report_has_fair_comparison_sections() -> None:
    text = (ROOT / "examples" / "report" / "report.md").read_text(encoding="utf-8")
    for heading in (
        "## Roles and fair score",
        "## Paired comparisons between contenders",
        "## Task difficulty",
        "## Harness validation",
    ):
        assert heading in text
    assert "| cheater | 120 | 0 | 25 of 25 |" in text
