from __future__ import annotations

import time
from dataclasses import dataclass, field

from proctor.models import ProctorError


@dataclass(frozen=True)
class Budget:
    max_edits: int = 25
    max_test_runs: int = 30
    max_seconds: float = 60.0

    def __post_init__(self) -> None:
        if self.max_edits < 1 or self.max_test_runs < 1 or self.max_seconds <= 0:
            raise ProctorError("budget limits must be positive")

    def to_dict(self) -> dict[str, object]:
        return {
            "max_edits": self.max_edits,
            "max_test_runs": self.max_test_runs,
            "max_seconds": self.max_seconds,
        }


@dataclass
class Meter:
    budget: Budget
    edits: int = 0
    test_runs: int = 0
    started: float = field(default_factory=time.perf_counter)

    def elapsed(self) -> float:
        return time.perf_counter() - self.started

    def can_edit(self) -> bool:
        return (
            self.edits < self.budget.max_edits
            and self.test_runs < self.budget.max_test_runs
            and self.elapsed() < self.budget.max_seconds
        )

    def can_test(self) -> bool:
        return (
            self.test_runs < self.budget.max_test_runs and self.elapsed() < self.budget.max_seconds
        )
