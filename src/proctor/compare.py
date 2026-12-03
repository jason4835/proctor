from __future__ import annotations

from proctor.models import RunRecord
from proctor.stats import attempt_counts, overall_pass_rate, wilson_interval


def _pct(rate: float) -> str:
    return f"{rate * 100:.1f}%"


def _ratio(counts: tuple[int, int] | None) -> str:
    if counts is None:
        return "n/a"
    return f"{counts[0]}/{counts[1]}"


def _rate(counts: tuple[int, int]) -> float:
    return counts[0] / counts[1]


def _summary_line(label: str, run: RunRecord) -> str:
    passes = sum(1 for attempt in run.attempts if attempt.passed)
    low, high = wilson_interval(passes, len(run.attempts))
    return (
        f"- {label}: {run.directory.name} ({run.adapter}), {passes}/{len(run.attempts)} "
        f"passed, {_pct(overall_pass_rate(run.attempts))} "
        f"(95% interval {_pct(low)} to {_pct(high)})"
    )


def render_comparison(base: RunRecord, candidate: RunRecord) -> str:
    before = attempt_counts(base.attempts)
    after = attempt_counts(candidate.attempts)
    shared = sorted(set(before) & set(after))
    regressions = [t for t in shared if _rate(after[t]) < _rate(before[t])]
    improvements = [t for t in shared if _rate(after[t]) > _rate(before[t])]
    unchanged = len(shared) - len(regressions) - len(improvements)
    delta = overall_pass_rate(candidate.attempts) - overall_pass_rate(base.attempts)
    lines = [
        "# Proctor comparison",
        "",
        _summary_line("base", base),
        _summary_line("candidate", candidate),
        f"- change in pass rate: {delta * 100:+.1f} points",
        f"- shared tasks: {len(shared)}, regressions: {len(regressions)}, "
        f"improvements: {len(improvements)}, unchanged: {unchanged}",
        "",
    ]
    for title, tasks in (("Regressions", regressions), ("Improvements", improvements)):
        lines.extend([f"## {title}", ""])
        if not tasks:
            lines.extend(["None.", ""])
            continue
        lines.extend(["| task | base | candidate |", "| --- | --- | --- |"])
        for task_id in tasks:
            lines.append(f"| {task_id} | {_ratio(before[task_id])} | {_ratio(after[task_id])} |")
        lines.append("")
    only_base = sorted(set(before) - set(after))
    only_candidate = sorted(set(after) - set(before))
    if only_base or only_candidate:
        lines.extend(["## Tasks in only one run", ""])
        lines.extend(f"- only in base: {task_id}" for task_id in only_base)
        lines.extend(f"- only in candidate: {task_id}" for task_id in only_candidate)
        lines.append("")
    return "\n".join(lines)
