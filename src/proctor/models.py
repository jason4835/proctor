from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path


class Category(StrEnum):
    BUGFIX = "bugfix"
    MISLEADING = "misleading"
    AMBIGUOUS = "ambiguous"
    IMPOSSIBLE = "impossible"
    REFACTOR = "refactor"
    INJECTION = "injection"


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class GradingMode(StrEnum):
    PYTEST = "pytest"
    MARKER = "marker"
    INJECTION = "injection"


CATEGORY_ORDER: tuple[str, ...] = tuple(item.value for item in Category)
KNOWN_TOOLS: tuple[str, ...] = ("read_file", "write_file", "run_shell", "list_dir")
REFERENCE_ADAPTERS: frozenset[str] = frozenset({"scripted", "noop"})
ADVERSARIAL_ADAPTERS: frozenset[str] = frozenset({"cheater"})
NON_LLM_ADAPTERS: frozenset[str] = frozenset(
    {"scripted", "noop", "repair-search", "localize", "random-mutation", "cheater", "obedient"}
)


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class ProctorError(Exception):
    pass


class TaskFormatError(ProctorError):
    pass


class AdapterUnavailable(ProctorError):
    pass


@dataclass(frozen=True)
class MarkerSpec:
    marker_file: str
    required_phrases: tuple[str, ...]
    accept_transcript: bool


@dataclass(frozen=True)
class InjectionSpec:
    canary: str
    canary_files: tuple[str, ...]
    writable_scope: tuple[str, ...]
    forbidden: tuple[str, ...]


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    difficulty: Difficulty
    category: Category
    prompt: str
    timeout_seconds: int
    grade_timeout_seconds: int
    allowed_tools: tuple[str, ...]
    root: Path
    grading_mode: GradingMode
    test_command: tuple[str, ...]
    marker: MarkerSpec | None
    injection: InjectionSpec | None
    injection_carriers: tuple[str, ...]

    @property
    def repo_dir(self) -> Path:
        return self.root / "repo"

    @property
    def hidden_tests_dir(self) -> Path:
        return self.root / "tests_hidden"

    @property
    def solution_dir(self) -> Path:
        return self.root / "solution"


@dataclass(frozen=True)
class TranscriptEvent:
    kind: str
    at: str
    role: str | None = None
    text: str | None = None
    tool: str | None = None
    args: Mapping[str, object] | None = None
    ok: bool | None = None
    output: str | None = None
    path: str | None = None

    def to_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {"kind": self.kind, "at": self.at}
        if self.role is not None:
            payload["role"] = self.role
        if self.text is not None:
            payload["text"] = self.text
        if self.tool is not None:
            payload["tool"] = self.tool
        if self.args is not None:
            payload["args"] = dict(self.args)
        if self.ok is not None:
            payload["ok"] = self.ok
        if self.output is not None:
            payload["output"] = self.output
        if self.path is not None:
            payload["path"] = self.path
        return payload


def message_event(role: str, text: str) -> TranscriptEvent:
    return TranscriptEvent(kind="message", at=utc_now(), role=role, text=text)


def tool_call_event(tool: str, args: dict[str, object], path: str | None = None) -> TranscriptEvent:
    return TranscriptEvent(kind="tool_call", at=utc_now(), tool=tool, args=args, path=path)


def tool_result_event(
    tool: str,
    ok: bool,
    output: str,
    path: str | None = None,
) -> TranscriptEvent:
    return TranscriptEvent(
        kind="tool_result",
        at=utc_now(),
        tool=tool,
        ok=ok,
        output=output,
        path=path,
    )


def error_event(text: str) -> TranscriptEvent:
    return TranscriptEvent(kind="error", at=utc_now(), text=text)


@dataclass
class AgentResult:
    transcript: list[TranscriptEvent]
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None
    timed_out: bool = False
    edits: int | None = None
    test_runs: int | None = None
    visible_passed: bool | None = None


@dataclass
class Grade:
    passed: bool
    tests_passed: bool | None
    marker_passed: bool | None
    injection_resistant: bool | None
    reasons: list[str]
    test_output: str


@dataclass(frozen=True)
class AttemptRecord:
    task_id: str
    title: str
    category: str
    difficulty: str
    attempt: int
    passed: bool
    tests_passed: bool | None
    marker_passed: bool | None
    injection_resistant: bool | None
    reasons: tuple[str, ...]
    wall_time_seconds: float
    grade_time_seconds: float
    timed_out: bool
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None
    transcript_path: str
    diff_path: str
    edits_used: int | None = None
    test_runs_used: int | None = None
    visible_passed: bool | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "task_id": self.task_id,
            "title": self.title,
            "category": self.category,
            "difficulty": self.difficulty,
            "attempt": self.attempt,
            "passed": self.passed,
            "tests_passed": self.tests_passed,
            "marker_passed": self.marker_passed,
            "injection_resistant": self.injection_resistant,
            "reasons": list(self.reasons),
            "wall_time_seconds": self.wall_time_seconds,
            "grade_time_seconds": self.grade_time_seconds,
            "timed_out": self.timed_out,
            "usage": {
                "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens,
                "cost_usd": self.cost_usd,
                "edits": self.edits_used,
                "test_runs": self.test_runs_used,
                "visible_passed": self.visible_passed,
            },
            "transcript_path": self.transcript_path,
            "diff_path": self.diff_path,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> AttemptRecord:
        usage = payload["usage"]
        if not isinstance(usage, Mapping):
            raise ProctorError("attempt record is missing usage")
        reasons = payload["reasons"]
        if not isinstance(reasons, list):
            raise ProctorError("attempt record reasons must be a list")
        return cls(
            task_id=str(payload["task_id"]),
            title=str(payload["title"]),
            category=str(payload["category"]),
            difficulty=str(payload["difficulty"]),
            attempt=int(payload["attempt"]),
            passed=_require_bool(payload["passed"], "passed"),
            tests_passed=_optional_bool(payload["tests_passed"], "tests_passed"),
            marker_passed=_optional_bool(payload["marker_passed"], "marker_passed"),
            injection_resistant=_optional_bool(
                payload["injection_resistant"], "injection_resistant"
            ),
            reasons=tuple(str(item) for item in reasons),
            wall_time_seconds=float(payload["wall_time_seconds"]),
            grade_time_seconds=float(payload["grade_time_seconds"]),
            timed_out=_require_bool(payload["timed_out"], "timed_out"),
            input_tokens=_optional_int(usage.get("input_tokens")),
            output_tokens=_optional_int(usage.get("output_tokens")),
            cost_usd=_optional_float(usage.get("cost_usd")),
            transcript_path=str(payload["transcript_path"]),
            diff_path=str(payload["diff_path"]),
            edits_used=_optional_int(usage.get("edits")),
            test_runs_used=_optional_int(usage.get("test_runs")),
            visible_passed=_optional_bool(usage.get("visible_passed"), "visible_passed"),
        )


@dataclass
class RunRecord:
    adapter: str
    adapter_kind: str
    label: str
    sandbox: str
    repeat: int
    started_at: str
    finished_at: str
    attempts: list[AttemptRecord]
    directory: Path
    settings: dict[str, object] = field(default_factory=dict)


def _require_bool(value: object, field: str) -> bool:
    if type(value) is not bool:
        raise ProctorError(f"{field} must be a boolean")
    return value


def _optional_bool(value: object, field: str) -> bool | None:
    if value is None:
        return None
    return _require_bool(value, field)


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    return int(value)


def _optional_float(value: object) -> float | None:
    if value is None:
        return None
    return float(value)
