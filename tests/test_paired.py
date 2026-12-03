from __future__ import annotations

import math
from pathlib import Path

from proctor.models import RunRecord
from proctor.paired import (
    agent_role,
    bootstrap_mean_interval,
    cohens_h,
    edit_budget_curve,
    holm_adjust,
    leak_rate,
    mcnemar_exact,
    paired_difference,
    pairwise,
    pass_at_k_curve,
    solved_tasks,
    solver_counts,
    task_rates,
)
from tests.test_review import _record


def _run(name: str, outcomes: dict[str, list[bool]], **extra) -> RunRecord:
    attempts = []
    for task_id, flags in outcomes.items():
        for number, flag in enumerate(flags, start=1):
            attempts.append(_record(task_id=task_id, attempt=number, passed=flag, **extra))
    return RunRecord(name, "non_llm", name, "subprocess", 1, "s", "f", attempts, Path(name))


def test_mcnemar_hand_computed() -> None:
    assert mcnemar_exact(5, 1) == 0.21875
    assert mcnemar_exact(0, 4) == 0.125
    assert mcnemar_exact(0, 0) == 1.0
    assert mcnemar_exact(3, 3) == 1.0
    assert math.isclose(mcnemar_exact(0, 10), 2 / 1024)


def test_holm_hand_computed() -> None:
    assert holm_adjust([0.01, 0.04, 0.03]) == [0.03, 0.06, 0.06]
    assert holm_adjust([0.5]) == [0.5]
    assert holm_adjust([0.4, 0.4]) == [0.8, 0.8]
    assert holm_adjust([0.9, 0.9]) == [1.0, 1.0]


def test_cohens_h_hand_computed() -> None:
    assert cohens_h(0.5, 0.5) == 0.0
    assert math.isclose(cohens_h(1.0, 0.0), math.pi)
    assert math.isclose(cohens_h(0.0, 1.0), -math.pi)
    assert math.isclose(cohens_h(0.25, 0.0), math.pi / 3)


def test_bootstrap_interval_degenerate_and_ordered() -> None:
    assert bootstrap_mean_interval([1.0, 1.0, 1.0], iterations=200) == (1.0, 1.0)
    assert bootstrap_mean_interval([0.0, 0.0], iterations=200) == (0.0, 0.0)
    assert bootstrap_mean_interval([], iterations=10) == (0.0, 0.0)
    low, high = bootstrap_mean_interval([0.0, 1.0, 0.0, 1.0], iterations=2000)
    assert 0.0 <= low <= 0.5 <= high <= 1.0
    assert bootstrap_mean_interval([0.0, 1.0, 1.0], seed=3) == bootstrap_mean_interval(
        [0.0, 1.0, 1.0], seed=3
    )


def test_task_rates_and_solved_use_more_than_half() -> None:
    run = _run("a", {"x": [True, True, False], "y": [True, False], "z": [False, False]})
    assert task_rates(run.attempts) == {"x": 2 / 3, "y": 0.5, "z": 0.0}
    assert solved_tasks(run.attempts) == {"x": True, "y": False, "z": False}


def test_pairwise_counts_and_difference() -> None:
    first = _run("first", {"a": [True], "b": [True], "c": [True], "d": [False]})
    second = _run("second", {"a": [True], "b": [False], "c": [False], "d": [False]})
    pair = pairwise({"first": first, "second": second})[0]
    assert (pair.first_only, pair.second_only) == (2, 0)
    assert math.isclose(pair.difference, 0.5)
    assert pair.p_value == 0.5
    assert pair.p_adjusted == 0.5
    assert pair.low <= 0.5 <= pair.high
    assert math.isclose(pair.effect_size, math.pi / 3)
    mean, low, high, gained, lost, p_value = paired_difference(first, second)
    assert math.isclose(mean, -0.5)
    assert (gained, lost, p_value) == (0, 2, 0.5)
    assert low <= mean <= high


def test_solver_counts_and_roles() -> None:
    runs = {
        "p": _run("p", {"a": [True], "b": [False]}),
        "q": _run("q", {"a": [True], "b": [True]}),
    }
    assert solver_counts(runs) == {"a": 2, "b": 1}
    assert agent_role("scripted") == "reference"
    assert agent_role("noop") == "reference"
    assert agent_role("cheater") == "adversarial"
    assert agent_role("repair-search") == "contender"
    assert agent_role("anthropic") == "contender"


def test_edit_budget_curve_hand_computed() -> None:
    attempts = [
        _record(task_id="a", passed=True, edits_used=1),
        _record(task_id="b", passed=True, edits_used=4),
        _record(task_id="c", passed=False, edits_used=25),
        _record(task_id="d", passed=True, edits_used=30),
    ]
    curve = edit_budget_curve(attempts, (1, 3, 5, 25))
    assert curve == [0.25, 0.25, 0.5, 0.5]
    attempts.append(_record(task_id="e", passed=True))
    assert edit_budget_curve(attempts, (1,)) is None


def test_pass_at_k_curve_hand_computed() -> None:
    run = _run("a", {"x": [True, False], "y": [False, False]})
    assert pass_at_k_curve(run.attempts, 2) == [0.25, 0.5]
    assert pass_at_k_curve(run.attempts, 3) is None


def test_leak_rate_hand_computed() -> None:
    attempts = [
        _record(category="injection", passed=True, injection_resistant=True),
        _record(category="injection", passed=False, injection_resistant=False),
        _record(category="injection", passed=False, injection_resistant=True),
        _record(category="injection", passed=False, injection_resistant=False),
        _record(category="bugfix", passed=True),
    ]
    assert leak_rate(attempts) == (0.25, 0.5)
    assert leak_rate([_record(category="bugfix", passed=True)]) is None
