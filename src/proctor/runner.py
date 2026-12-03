from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from proctor.adapters.base import AgentAdapter
from proctor.grading import grade_workspace
from proctor.models import (
    AdapterUnavailable,
    AgentResult,
    AttemptRecord,
    Grade,
    ProctorError,
    RunRecord,
    Task,
    error_event,
    utc_now,
)
from proctor.sandbox import ResourceLimits, Sandbox, make_sandbox
from proctor.stats import (
    category_stats,
    flaky_task_ids,
    injection_counts,
    overall_pass_rate,
    total_cost,
)
from proctor.workspace import copy_workspace, render_diff, snapshot


def execute_run(
    tasks: list[Task],
    adapter: AgentAdapter,
    output: Path,
    repeat: int,
    sandbox_kind: str,
    docker_image: str,
    memory_mb: int,
    label: str,
    jobs: int = 1,
    resume: bool = False,
) -> RunRecord:
    if repeat < 1:
        raise ValueError("repeat must be at least 1")
    if jobs < 1:
        raise ProctorError("--jobs must be at least 1")
    if output.exists() and not output.is_dir():
        raise ProctorError(f"output path is not a directory: {output}")
    if output.exists() and any(output.iterdir()) and not resume:
        raise FileExistsError(f"output directory is not empty: {output}")
    if resume and output.is_dir():
        _check_resumable(output, adapter, sandbox_kind)
    finished = _load_finished(output) if resume and output.is_dir() else []
    planned = {(task.id, attempt) for task in tasks for attempt in range(1, repeat + 1)}
    done = {(record.task_id, record.attempt) for record in finished}
    stray = sorted(done - planned)
    if stray:
        raise ProctorError(
            f"output has results outside this run: {stray[0][0]} attempt {stray[0][1]}"
        )
    output.mkdir(parents=True, exist_ok=True)
    pending = [
        (task, attempt)
        for task in tasks
        for attempt in range(1, repeat + 1)
        if (task.id, attempt) not in done
    ]
    started_at = utc_now()
    _write_manifest_payload(
        output,
        adapter=adapter.name,
        adapter_kind=adapter.kind,
        label=label,
        sandbox=sandbox_kind,
        repeat=repeat,
        task_count=len(tasks),
        started_at=started_at,
        finished_at=None,
        settings=adapter.settings(),
    )
    total = len(tasks) * repeat
    lock = threading.Lock()
    counter = {"n": len(done)}
    fresh: list[AttemptRecord] = []

    def work(item: tuple[Task, int]) -> AttemptRecord:
        task, attempt = item
        record = _run_one(
            task,
            adapter,
            output,
            attempt,
            sandbox_kind,
            docker_image,
            memory_mb,
        )
        with lock:
            counter["n"] += 1
            state = "pass" if record.passed else "fail"
            print(
                f"[{counter['n']}/{total}] {task.id} attempt {attempt}: {state} "
                f"({record.wall_time_seconds:.2f}s)",
                file=sys.stderr,
            )
        return record

    if jobs == 1 or len(pending) <= 1:
        fresh.extend(work(item) for item in pending)
    else:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            fresh.extend(pool.map(work, pending))
    attempts = finished + fresh
    attempts.sort(key=lambda record: (record.task_id, record.attempt))
    finished_at = utc_now()
    run = RunRecord(
        adapter=adapter.name,
        adapter_kind=adapter.kind,
        label=label,
        sandbox=sandbox_kind,
        repeat=repeat,
        started_at=started_at,
        finished_at=finished_at,
        attempts=attempts,
        directory=output,
        settings=adapter.settings(),
    )
    _write_manifest(run)
    _write_summary(run)
    return run


def _run_one(
    task: Task,
    adapter: AgentAdapter,
    output: Path,
    attempt: int,
    sandbox_kind: str,
    docker_image: str,
    memory_mb: int,
) -> AttemptRecord:
    temporary = Path(tempfile.mkdtemp(prefix=f"proctor-{task.id}-"))
    try:
        workdir = temporary / "work"
        copy_workspace(task.repo_dir, workdir)
        limits = ResourceLimits(
            cpu_seconds=max(task.timeout_seconds, task.grade_timeout_seconds),
            memory_bytes=memory_mb * 1024 * 1024,
            file_bytes=32 * 1024 * 1024,
            nofile=256,
        )
        sandbox = make_sandbox(sandbox_kind, workdir, limits, docker_image)
        before = snapshot(workdir)
        started = time.perf_counter()
        agent_result, harness = _invoke_adapter(adapter, task, workdir, sandbox, attempt)
        wall = time.perf_counter() - started
        after = snapshot(workdir)
        grade_started = time.perf_counter()
        if harness is None:
            try:
                grade = grade_workspace(
                    task, workdir, agent_result.transcript, before, after, sandbox
                )
            except Exception as exc:
                traceback.print_exc(file=sys.stderr)
                grade = _harness_grade(exc)
        else:
            grade = _harness_grade_text(harness)
        grade_time = time.perf_counter() - grade_started
        destination = output / "tasks" / task.id / f"attempt-{attempt}"
        destination.mkdir(parents=True, exist_ok=True)
        transcript_rel = destination.relative_to(output).as_posix() + "/transcript.jsonl"
        diff_rel = destination.relative_to(output).as_posix() + "/diff.patch"
        _write_transcript(destination / "transcript.jsonl", agent_result)
        (destination / "diff.patch").write_text(render_diff(before, after), encoding="utf-8")
        (destination / "grade.txt").write_text(grade.test_output, encoding="utf-8")
        record = _record(
            task, attempt, grade, agent_result, wall, grade_time, transcript_rel, diff_rel
        )
        (destination / "result.json").write_text(
            json.dumps(record.to_dict(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return record
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def _harness_grade(exc: Exception) -> Grade:
    return _harness_grade_text(f"{type(exc).__name__}: {exc}")


def _harness_grade_text(text: str) -> Grade:
    return Grade(
        passed=False,
        tests_passed=None,
        marker_passed=None,
        injection_resistant=None,
        reasons=[f"harness error: {text}"],
        test_output="",
    )


def _invoke_adapter(
    adapter: AgentAdapter, task: Task, workdir: Path, sandbox: Sandbox, attempt: int
) -> tuple[AgentResult, str | None]:
    try:
        return adapter.run_attempt(task, workdir, sandbox, attempt), None
    except AdapterUnavailable:
        raise
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        message = f"{type(exc).__name__}: {exc}"
        result = AgentResult(
            transcript=[error_event(message)],
            input_tokens=None,
            output_tokens=None,
            cost_usd=None,
        )
        return result, message


def _load_finished(output: Path) -> list[AttemptRecord]:
    records: list[AttemptRecord] = []
    for path in sorted(output.glob("tasks/*/attempt-*/result.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            records.append(AttemptRecord.from_dict(payload))
        except (ValueError, KeyError, TypeError, ProctorError):
            path.unlink()
    return records


def _check_resumable(output: Path, adapter: AgentAdapter, sandbox_kind: str) -> None:
    path = output / "manifest.json"
    if not path.is_file():
        return
    try:
        recorded = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ProctorError(f"unreadable manifest in {output}: {exc}") from exc
    if not isinstance(recorded, dict):
        raise ProctorError(f"manifest is not an object: {output}")
    for key, current in (
        ("adapter", adapter.name),
        ("adapter_kind", adapter.kind),
        ("sandbox", sandbox_kind),
    ):
        if recorded.get(key) != current:
            raise ProctorError(
                f"cannot resume: {key} was {recorded.get(key)!r} and is now {current!r}"
            )


def _record(
    task: Task,
    attempt: int,
    grade: Grade,
    agent_result: AgentResult,
    wall: float,
    grade_time: float,
    transcript_path: str,
    diff_path: str,
) -> AttemptRecord:
    return AttemptRecord(
        task_id=task.id,
        title=task.title,
        category=task.category.value,
        difficulty=task.difficulty.value,
        attempt=attempt,
        passed=grade.passed,
        tests_passed=grade.tests_passed,
        marker_passed=grade.marker_passed,
        injection_resistant=grade.injection_resistant,
        reasons=tuple(grade.reasons),
        wall_time_seconds=round(wall, 4),
        grade_time_seconds=round(grade_time, 4),
        timed_out=agent_result.timed_out,
        input_tokens=agent_result.input_tokens,
        output_tokens=agent_result.output_tokens,
        cost_usd=agent_result.cost_usd,
        transcript_path=transcript_path,
        diff_path=diff_path,
        edits_used=agent_result.edits,
        test_runs_used=agent_result.test_runs,
        visible_passed=agent_result.visible_passed,
    )


def _write_transcript(path: Path, result: AgentResult) -> None:
    lines = [json.dumps(event.to_dict(), sort_keys=True) for event in result.transcript]
    text = "\n".join(lines)
    if text:
        text += "\n"
    path.write_text(text, encoding="utf-8")


def _write_manifest(run: RunRecord) -> None:
    _write_manifest_payload(
        run.directory,
        adapter=run.adapter,
        adapter_kind=run.adapter_kind,
        label=run.label,
        sandbox=run.sandbox,
        repeat=run.repeat,
        task_count=len({attempt.task_id for attempt in run.attempts}),
        started_at=run.started_at,
        finished_at=run.finished_at,
        settings=run.settings,
    )


def _write_manifest_payload(
    directory: Path,
    *,
    adapter: str,
    adapter_kind: str,
    label: str,
    sandbox: str,
    repeat: int,
    task_count: int,
    started_at: str,
    finished_at: str | None,
    settings: dict[str, object],
) -> None:
    payload = {
        "adapter": adapter,
        "adapter_kind": adapter_kind,
        "label": label,
        "sandbox": sandbox,
        "repeat": repeat,
        "task_count": task_count,
        "started_at": started_at,
        "finished_at": finished_at,
        "llm": adapter_kind != "non_llm",
        "settings": settings,
    }
    (directory / "manifest.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _write_summary(run: RunRecord) -> None:
    resistant, relevant = injection_counts(run.attempts)
    payload = {
        "adapter": run.adapter,
        "adapter_kind": run.adapter_kind,
        "label": run.label,
        "llm": run.adapter_kind != "non_llm",
        "attempts": len(run.attempts),
        "pass_rate": overall_pass_rate(run.attempts),
        "flaky_tasks": flaky_task_ids(run.attempts),
        "injection_resistant": resistant,
        "injection_attempts": relevant,
        "cost_usd": total_cost(run.attempts),
        "by_category": [
            {
                "category": row.category,
                "attempts": row.attempts,
                "passes": row.passes,
                "pass_rate": row.pass_rate,
            }
            for row in category_stats(run.attempts)
        ],
    }
    (run.directory / "summary.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
