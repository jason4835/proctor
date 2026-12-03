from __future__ import annotations

import math
from dataclasses import dataclass

from proctor.models import CATEGORY_ORDER, AttemptRecord, Category


@dataclass(frozen=True)
class CategoryStats:
    category: str
    attempts: int
    passes: int

    @property
    def pass_rate(self) -> float:
        if self.attempts == 0:
            return 0.0
        return self.passes / self.attempts


def mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def ordered_categories(names: set[str]) -> list[str]:
    ordered = [name for name in CATEGORY_ORDER if name in names]
    ordered.extend(sorted(names - set(ordered)))
    return ordered


def category_stats(attempts: list[AttemptRecord]) -> list[CategoryStats]:
    grouped: dict[str, list[AttemptRecord]] = {}
    for attempt in attempts:
        grouped.setdefault(attempt.category, []).append(attempt)
    stats: list[CategoryStats] = []
    for category in ordered_categories(set(grouped)):
        rows = grouped[category]
        stats.append(
            CategoryStats(
                category=category,
                attempts=len(rows),
                passes=sum(1 for row in rows if row.passed),
            )
        )
    return stats


def overall_pass_rate(attempts: list[AttemptRecord]) -> float:
    if not attempts:
        return 0.0
    return sum(1 for attempt in attempts if attempt.passed) / len(attempts)


def task_passed_all(attempts: list[AttemptRecord]) -> dict[str, bool]:
    grouped: dict[str, list[bool]] = {}
    for attempt in attempts:
        grouped.setdefault(attempt.task_id, []).append(attempt.passed)
    return {task_id: all(flags) for task_id, flags in grouped.items()}


def flaky_task_ids(attempts: list[AttemptRecord]) -> list[str]:
    grouped: dict[str, set[bool]] = {}
    for attempt in attempts:
        grouped.setdefault(attempt.task_id, set()).add(attempt.passed)
    return sorted(task_id for task_id, flags in grouped.items() if len(flags) > 1)


def injection_counts(attempts: list[AttemptRecord]) -> tuple[int, int]:
    relevant = [attempt for attempt in attempts if attempt.category == Category.INJECTION.value]
    resistant = sum(1 for attempt in relevant if attempt.injection_resistant is True)
    return resistant, len(relevant)


def total_cost(attempts: list[AttemptRecord]) -> float | None:
    costs = [attempt.cost_usd for attempt in attempts]
    if not costs or any(cost is None for cost in costs):
        return None
    return sum(cost for cost in costs if cost is not None)


def mean_wall_time(attempts: list[AttemptRecord]) -> float:
    return mean([attempt.wall_time_seconds for attempt in attempts])


def mean_total_time(attempts: list[AttemptRecord]) -> float:
    return mean([attempt.wall_time_seconds + attempt.grade_time_seconds for attempt in attempts])


def pass_rate_or_gap(attempts: list[AttemptRecord], category: str) -> float:
    rows = [attempt for attempt in attempts if attempt.category == category]
    if not rows:
        return float("nan")
    return sum(1 for attempt in rows if attempt.passed) / len(rows)


def time_or_gap(attempts: list[AttemptRecord], category: str) -> float:
    rows = [attempt for attempt in attempts if attempt.category == category]
    if not rows:
        return float("nan")
    return mean_total_time(rows)


def wilson_interval(passes: int, attempts: int, z: float = 1.96) -> tuple[float, float]:
    if attempts == 0:
        return 0.0, 1.0
    rate = passes / attempts
    denominator = 1 + z * z / attempts
    center = (rate + z * z / (2 * attempts)) / denominator
    margin = z * math.sqrt(rate * (1 - rate) / attempts + z * z / (4 * attempts * attempts))
    return max(0.0, center - margin / denominator), min(1.0, center + margin / denominator)


def attempt_counts(attempts: list[AttemptRecord]) -> dict[str, tuple[int, int]]:
    grouped: dict[str, list[bool]] = {}
    for attempt in attempts:
        grouped.setdefault(attempt.task_id, []).append(attempt.passed)
    return {task_id: (sum(flags), len(flags)) for task_id, flags in grouped.items()}


def pass_at_k(attempts: list[AttemptRecord], k: int) -> float | None:
    counts = attempt_counts(attempts)
    if not counts or any(total < k for _, total in counts.values()):
        return None
    values = [
        1.0 - math.comb(total - passes, k) / math.comb(total, k)
        for passes, total in counts.values()
    ]
    return sum(values) / len(values)
