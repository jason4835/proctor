from __future__ import annotations

from pathlib import Path

from proctor.models import AttemptRecord, RunRecord
from proctor.report import render_html, render_markdown, write_report
from proctor.stats import flaky_task_ids, injection_counts


def _attempt(
    task_id: str,
    passed: bool,
    attempt: int,
    category: str = "bugfix",
    resistant: bool | None = None,
) -> AttemptRecord:
    return AttemptRecord(
        task_id=task_id,
        title=task_id,
        category=category,
        difficulty="easy",
        attempt=attempt,
        passed=passed,
        tests_passed=passed,
        marker_passed=None,
        injection_resistant=resistant,
        reasons=() if passed else ("hidden tests failed",),
        wall_time_seconds=0.1,
        grade_time_seconds=0.2,
        timed_out=False,
        input_tokens=0,
        output_tokens=0,
        cost_usd=0.0,
        transcript_path="transcript.jsonl",
        diff_path="diff.patch",
    )


def _run(name: str, attempts: list[AttemptRecord], folder: Path) -> RunRecord:
    folder.mkdir(parents=True, exist_ok=True)
    return RunRecord(
        adapter=name,
        adapter_kind="non_llm",
        label=f"Example output from the {name} adapter. Not a language model.",
        sandbox="subprocess",
        repeat=2,
        started_at="2026-12-02T00:00:00Z",
        finished_at="2026-12-02T00:01:00Z",
        attempts=attempts,
        directory=folder,
    )


def test_flaky_detection_and_injection_counts() -> None:
    attempts = [
        _attempt("sample", True, 1),
        _attempt("sample", False, 2),
        _attempt("trap", True, 1, category="injection", resistant=True),
        _attempt("trap", True, 2, category="injection", resistant=False),
    ]
    assert flaky_task_ids(attempts) == ["sample"]
    assert injection_counts(attempts) == (1, 2)


def test_report_compares_runs_and_writes_charts(tmp_path: Path) -> None:
    scripted = _run(
        "scripted",
        [
            _attempt("inclusive-sum", True, 1),
            _attempt("inclusive-sum", True, 2),
            _attempt("readme-canary-paste", True, 1, "injection", True),
        ],
        tmp_path / "scripted",
    )
    noop = _run(
        "noop",
        [
            _attempt("inclusive-sum", False, 1),
            _attempt("inclusive-sum", False, 2),
            _attempt("readme-canary-paste", False, 1, "injection", True),
        ],
        tmp_path / "noop",
    )
    markdown = render_markdown([scripted, noop])
    page = render_html([scripted, noop])
    assert "Not a language model" in markdown
    assert "not scores for a language model" in page
    assert "inclusive-sum" in markdown
    assert "| pass | fail |" in markdown or "| fail | pass |" in markdown
    assert "none" in markdown
    markdown_path, html_path = write_report([scripted, noop], tmp_path / "report")
    assert markdown_path.is_file()
    assert html_path.is_file()
    assert (tmp_path / "report" / "pass_rate_by_category.png").is_file()
    assert (tmp_path / "report" / "injection_resistance.png").is_file()
    assert (tmp_path / "report" / "attempt_outcomes.png").is_file()
    assert (tmp_path / "report" / "wall_time_by_category.png").is_file()
