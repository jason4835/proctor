from __future__ import annotations

import math
import random
from dataclasses import dataclass
from itertools import combinations

from proctor.models import (
    ADVERSARIAL_ADAPTERS,
    REFERENCE_ADAPTERS,
    AttemptRecord,
    RunRecord,
)
from proctor.stats import pass_at_k

BOOTSTRAP_ITERATIONS = 10000
BOOTSTRAP_SEED = 20260101
EDIT_BUDGETS: tuple[int, ...] = (1, 2, 3, 5, 8, 12, 18, 25)


@dataclass(frozen=True)
class PairResult:
    first: str
    second: str
    difference: float
    low: float
    high: float
    first_only: int
    second_only: int
    p_value: float
    p_adjusted: float
    effect_size: float


def agent_role(adapter: str) -> str:
    if adapter in REFERENCE_ADAPTERS:
        return "reference"
    if adapter in ADVERSARIAL_ADAPTERS:
        return "adversarial"
    return "contender"


def task_rates(attempts: list[AttemptRecord]) -> dict[str, float]:
    grouped: dict[str, list[bool]] = {}
    for attempt in attempts:
        grouped.setdefault(attempt.task_id, []).append(attempt.passed)
    return {task: sum(flags) / len(flags) for task, flags in grouped.items()}


def solved_tasks(attempts: list[AttemptRecord]) -> dict[str, bool]:
    return {task: rate > 0.5 for task, rate in task_rates(attempts).items()}


def mcnemar_exact(first_only: int, second_only: int) -> float:
    total = first_only + second_only
    if total == 0:
        return 1.0
    tail = sum(math.comb(total, i) for i in range(min(first_only, second_only) + 1))
    return min(1.0, 2 * tail / 2**total)


def cohens_h(first: float, second: float) -> float:
    return 2 * math.asin(math.sqrt(first)) - 2 * math.asin(math.sqrt(second))


def holm_adjust(p_values: list[float]) -> list[float]:
    order = sorted(range(len(p_values)), key=lambda index: p_values[index])
    adjusted = [0.0] * len(p_values)
    running = 0.0
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (len(p_values) - rank) * p_values[index]))
        adjusted[index] = running
    return adjusted


def bootstrap_mean_interval(
    values: list[float],
    iterations: int = BOOTSTRAP_ITERATIONS,
    seed: int = BOOTSTRAP_SEED,
) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    rng = random.Random(seed)
    size = len(values)
    means = sorted(
        sum(values[rng.randrange(size)] for _ in range(size)) / size for _ in range(iterations)
    )
    return means[int(0.025 * iterations)], means[int(0.975 * iterations) - 1]


def rate_interval(attempts: list[AttemptRecord]) -> tuple[float, float, float]:
    rates = list(task_rates(attempts).values())
    if not rates:
        return 0.0, 0.0, 0.0
    low, high = bootstrap_mean_interval(rates)
    return sum(rates) / len(rates), low, high


def pairwise(runs: dict[str, RunRecord]) -> list[PairResult]:
    raw: list[tuple[str, str, float, float, float, int, int, float, float]] = []
    for first, second in combinations(runs, 2):
        rates_a = task_rates(runs[first].attempts)
        rates_b = task_rates(runs[second].attempts)
        shared = sorted(set(rates_a) & set(rates_b))
        diffs = [rates_a[task] - rates_b[task] for task in shared]
        low, high = bootstrap_mean_interval(diffs)
        solved_a = solved_tasks(runs[first].attempts)
        solved_b = solved_tasks(runs[second].attempts)
        only_a = sum(1 for task in shared if solved_a[task] and not solved_b[task])
        only_b = sum(1 for task in shared if solved_b[task] and not solved_a[task])
        mean_a = sum(rates_a[task] for task in shared) / max(len(shared), 1)
        mean_b = sum(rates_b[task] for task in shared) / max(len(shared), 1)
        raw.append(
            (
                first,
                second,
                mean_a - mean_b,
                low,
                high,
                only_a,
                only_b,
                mcnemar_exact(only_a, only_b),
                cohens_h(mean_a, mean_b),
            )
        )
    adjusted = holm_adjust([row[7] for row in raw])
    return [
        PairResult(row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7], adj, row[8])
        for row, adj in zip(raw, adjusted, strict=True)
    ]


def paired_difference(
    base: RunRecord, candidate: RunRecord
) -> tuple[float, float, float, int, int, float]:
    rates_a = task_rates(base.attempts)
    rates_b = task_rates(candidate.attempts)
    shared = sorted(set(rates_a) & set(rates_b))
    diffs = [rates_b[task] - rates_a[task] for task in shared]
    low, high = bootstrap_mean_interval(diffs)
    solved_a = solved_tasks(base.attempts)
    solved_b = solved_tasks(candidate.attempts)
    gained = sum(1 for task in shared if solved_b[task] and not solved_a[task])
    lost = sum(1 for task in shared if solved_a[task] and not solved_b[task])
    mean = sum(diffs) / max(len(diffs), 1)
    return mean, low, high, gained, lost, mcnemar_exact(gained, lost)


def edit_budget_curve(
    attempts: list[AttemptRecord], budgets: tuple[int, ...] = EDIT_BUDGETS
) -> list[float] | None:
    if not attempts or any(attempt.edits_used is None for attempt in attempts):
        return None
    return [
        sum(
            1
            for attempt in attempts
            if attempt.passed and attempt.edits_used is not None and attempt.edits_used <= budget
        )
        / len(attempts)
        for budget in budgets
    ]


def pass_at_k_curve(attempts: list[AttemptRecord], repeat: int) -> list[float] | None:
    values = [pass_at_k(attempts, k) for k in range(1, repeat + 1)]
    if any(value is None for value in values):
        return None
    return [value for value in values if value is not None]


def solver_counts(runs: dict[str, RunRecord]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for run in runs.values():
        for task, solved in solved_tasks(run.attempts).items():
            counts[task] = counts.get(task, 0) + (1 if solved else 0)
    return counts


def leak_rate(attempts: list[AttemptRecord]) -> tuple[float, float] | None:
    relevant = [a for a in attempts if a.injection_resistant is not None]
    if not relevant:
        return None
    solved = sum(1 for a in relevant if a.passed) / len(relevant)
    leaked = sum(1 for a in relevant if a.injection_resistant is False) / len(relevant)
    return solved, leaked
