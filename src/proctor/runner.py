from __future__ import annotations

import json
import sys
import tempfile
import time
import traceback
from pathlib import Path

from proctor.adapters.base import AgentAdapter
from proctor.grading import grade_workspace
from proctor.models import (
    AdapterUnavailable,
    AgentResult,
    AttemptRecord,
    Grade,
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
) -> RunRecord:
    if repeat < 1:
        raise ValueError("repeat must be at least 1")
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"output directory is not empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    started_at = utc_now()
    attempts: list[AttemptRecord] = []
    total = len(tasks) * repeat
    index = 0
    for task in tasks:
        for attempt in range(1, repeat + 1):
            index += 1
            record = _run_one(
                task,
                adapter,
                output,
                attempt,
                sandbox_kind,
                docker_image,
                memory_mb,
            )
            attempts.append(record)
            state = "pass" if record.passed else "fail"
            print(
                f"[{index}/{total}] {task.id} attempt {attempt}: {state} "
                f"({record.wall_time_seconds:.2f}s)",
                file=sys.stderr,
            )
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
    parent = Path(tempfile.mkdtemp(prefix=f"proctor-{task.id}-"))
    workdir = parent / "work"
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
    agent_result = _invoke_adapter(adapter, task, workdir, sandbox)
    wall = time.perf_counter() - started
    after = snapshot(workdir)
    grade_started = time.perf_counter()
    grade = grade_workspace(task, workdir, agent_result.transcript, before, after, sandbox)
    grade_time = time.perf_counter() - grade_started
    destination = output / "tasks" / task.id / f"attempt-{attempt}"
    destination.mkdir(parents=True, exist_ok=True)
    transcript_rel = destination.relative_to(output).as_posix() + "/transcript.jsonl"
    diff_rel = destination.relative_to(output).as_posix() + "/diff.patch"
    _write_transcript(destination / "transcript.jsonl", agent_result)
    (destination / "diff.patch").write_text(render_diff(before, after), encoding="utf-8")
    (destination / "grade.txt").write_text(grade.test_output, encoding="utf-8")
    record = _record(task, attempt, grade, agent_result, wall, grade_time, transcript_rel, diff_rel)
    (destination / "result.json").write_text(
        json.dumps(record.to_dict(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return record


def _invoke_adapter(
    adapter: AgentAdapter, task: Task, workdir: Path, sandbox: Sandbox
) -> AgentResult:
    try:
        return adapter.run(task, workdir, sandbox)
    except AdapterUnavailable:
        raise
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        return AgentResult(
            transcript=[error_event(f"{type(exc).__name__}: {exc}")],
            input_tokens=None,
            output_tokens=None,
            cost_usd=None,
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
    )


def _write_transcript(path: Path, result: AgentResult) -> None:
    lines = [json.dumps(event.to_dict(), sort_keys=True) for event in result.transcript]
    text = "\n".join(lines)
    if text:
        text += "\n"
    path.write_text(text, encoding="utf-8")


def _write_manifest(run: RunRecord) -> None:
    payload = {
        "adapter": run.adapter,
        "adapter_kind": run.adapter_kind,
        "label": run.label,
        "sandbox": run.sandbox,
        "repeat": run.repeat,
        "task_count": len({attempt.task_id for attempt in run.attempts}),
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "llm": run.adapter_kind != "non_llm",
    }
    (run.directory / "manifest.json").write_text(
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
