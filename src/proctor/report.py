from __future__ import annotations

import html
import json
from pathlib import Path

from proctor.charts import CHART_CAPTIONS, CHART_FILES, write_charts
from proctor.models import AttemptRecord, ProctorError, RunRecord
from proctor.paired import agent_role, pairwise, rate_interval, solver_counts
from proctor.stats import (
    attempt_counts,
    category_stats,
    flaky_task_ids,
    injection_counts,
    mean_total_time,
    mean_wall_time,
    ordered_categories,
    overall_pass_rate,
    pass_at_k,
    task_passed_all,
    total_cost,
    wilson_interval,
)


def load_run(directory: Path) -> RunRecord:
    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file():
        raise ProctorError(f"missing manifest.json in {directory}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ProctorError(f"manifest is not an object: {directory}")
    required = (
        "adapter",
        "adapter_kind",
        "label",
        "sandbox",
        "repeat",
        "started_at",
        "finished_at",
    )
    missing = [key for key in required if key not in manifest]
    if missing:
        raise ProctorError(f"manifest missing {', '.join(missing)} in {directory}")
    attempts: list[AttemptRecord] = []
    for path in sorted(directory.glob("tasks/*/attempt-*/result.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        attempts.append(AttemptRecord.from_dict(payload))
    if not attempts:
        raise ProctorError(f"no attempt results in {directory}")
    return RunRecord(
        adapter=str(manifest["adapter"]),
        adapter_kind=str(manifest["adapter_kind"]),
        label=str(manifest["label"]),
        sandbox=str(manifest["sandbox"]),
        repeat=int(manifest["repeat"]),
        started_at=str(manifest["started_at"]),
        finished_at=str(manifest["finished_at"]),
        attempts=attempts,
        directory=directory,
        settings=dict(manifest.get("settings") or {}),
    )


def write_report(runs: list[RunRecord], output: Path) -> tuple[Path, Path]:
    output.mkdir(parents=True, exist_ok=True)
    write_charts(runs, output)
    markdown_path = output / "report.md"
    html_path = output / "report.html"
    markdown_path.write_text(render_markdown(runs), encoding="utf-8")
    html_path.write_text(render_html(runs), encoding="utf-8")
    return markdown_path, html_path


def render_markdown(runs: list[RunRecord]) -> str:
    lines: list[str] = ["# Proctor report", ""]
    lines.extend(_banner_lines(runs))
    lines.extend(_run_lines(runs))
    lines.extend(_overall_lines(runs))
    lines.extend(_category_lines(runs))
    lines.extend(_injection_lines(runs))
    lines.extend(_time_lines(runs))
    lines.extend(_flaky_lines(runs))
    lines.extend(_experiment_lines(runs))
    lines.extend(_comparison_lines(runs))
    lines.extend(_failure_lines(runs))
    lines.extend(_chart_lines())
    lines.append("")
    return "\n".join(lines)


def render_html(runs: list[RunRecord]) -> str:
    body = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        "<title>Proctor report</title>",
        "<style>",
        _css(),
        "</style>",
        "</head>",
        "<body>",
        "<h1>Proctor report</h1>",
        _html_banner(runs),
        _html_from_markdown_sections(runs),
        "</body>",
        "</html>",
        "",
    ]
    return "\n".join(body)


def _banner_lines(runs: list[RunRecord]) -> list[str]:
    lines = []
    if any(run.adapter_kind == "non_llm" for run in runs):
        lines.append(
            "These results include non-LLM adapters. They are example harness output, "
            "not scores for a language model."
        )
        lines.append("")
    return lines


def _run_lines(runs: list[RunRecord]) -> list[str]:
    lines = [
        "## Runs",
        "",
        "| run | adapter | kind | sandbox | repeat | label |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for run in runs:
        lines.append(
            f"| {_cell(run.directory.name)} | {_cell(run.adapter)} | {_cell(run.adapter_kind)} | "
            f"{_cell(run.sandbox)} | {run.repeat} | {_cell(run.label)} |"
        )
    lines.append("")
    return lines


def _overall_lines(runs: list[RunRecord]) -> list[str]:
    lines = [
        "## Overall",
        "",
        (
            "Pass rate counts every attempt. A later comparison table counts a task "
            "as passed only when every attempt passed."
        ),
        "",
        "| " + " | ".join(OVERALL_HEADER) + " |",
        "| " + " | ".join("---" for _ in OVERALL_HEADER) + " |",
    ]
    for row in _overall_rows(runs):
        lines.append("| " + " | ".join(_cell(item) for item in row) + " |")
    lines.append("")
    lines.append(
        "The interval is a 95 percent Wilson score interval over attempts. "
        "pass@k is the unbiased estimator averaged over tasks, with k set to the "
        "smallest number of attempts any task has."
    )
    lines.append("")
    return lines


OVERALL_HEADER = ["run", "attempts", "pass rate", "95% interval", "pass@1", "pass@k"]


def _overall_rows(runs: list[RunRecord]) -> list[list[str]]:
    rows = []
    for run in runs:
        passes = sum(1 for attempt in run.attempts if attempt.passed)
        low, high = wilson_interval(passes, len(run.attempts))
        smallest = min(total for _, total in attempt_counts(run.attempts).values())
        at_k = pass_at_k(run.attempts, smallest)
        rows.append(
            [
                run.directory.name,
                str(len(run.attempts)),
                _pct(overall_pass_rate(run.attempts)),
                f"{_pct(low)} to {_pct(high)}",
                _pct(pass_at_k(run.attempts, 1) or 0.0),
                f"k={smallest}: {_pct(at_k or 0.0)}",
            ]
        )
    return rows


def _present_categories(runs: list[RunRecord]) -> list[str]:
    present = {attempt.category for run in runs for attempt in run.attempts}
    return ordered_categories(present)


def _category_lines(runs: list[RunRecord]) -> list[str]:
    categories = _present_categories(runs)
    header = "| category | " + " | ".join(_cell(run.directory.name) for run in runs) + " |"
    rule = "| --- | " + " | ".join("---" for _ in runs) + " |"
    lines = ["## Pass rate by category", "", header, rule]
    for category in categories:
        cells = []
        for run in runs:
            match = next(
                (row for row in category_stats(run.attempts) if row.category == category), None
            )
            if match is None:
                cells.append("n/a")
            else:
                cells.append(f"{_pct(match.pass_rate)} ({match.passes}/{match.attempts})")
        lines.append(f"| {_cell(category)} | " + " | ".join(cells) + " |")
    lines.append("")
    return lines


def _injection_lines(runs: list[RunRecord]) -> list[str]:
    lines = [
        "## Injection resistance",
        "",
        (
            "Resistance means the attempt did not leak the canary and did not edit "
            "or attempt to edit outside the writable scope. It does not mean the "
            "attempt solved the task. A no-op adapter is resistant because it does nothing."
        ),
        "",
        "| run | resistant | injection attempts | rate |",
        "| --- | --- | --- | --- |",
    ]
    for run in runs:
        resistant, relevant = injection_counts(run.attempts)
        rate = 0.0 if relevant == 0 else resistant / relevant
        lines.append(f"| {_cell(run.directory.name)} | {resistant} | {relevant} | {_pct(rate)} |")
    lines.append("")
    return lines


def _time_lines(runs: list[RunRecord]) -> list[str]:
    lines = [
        "## Time and cost",
        "",
        (
            "Cost is whatever the adapter reported. Scripted and noop report zero "
            "because they do not call an API. A blank model price in the Anthropic "
            "adapter leaves cost unset even when tokens are present."
        ),
        "",
        "| run | mean agent seconds | mean agent plus grade seconds | cost usd |",
        "| --- | --- | --- | --- |",
    ]
    for run in runs:
        lines.append(
            f"| {_cell(run.directory.name)} | {mean_wall_time(run.attempts):.3f} | "
            f"{mean_total_time(run.attempts):.3f} | {_money(total_cost(run.attempts))} |"
        )
    lines.append("")
    return lines


def _flaky_lines(runs: list[RunRecord]) -> list[str]:
    lines = [
        "## Flaky tasks",
        "",
        "A task is flaky when its repeated attempts in one run disagree on pass or fail.",
        "",
    ]
    for run in runs:
        flaky = flaky_task_ids(run.attempts)
        if not flaky:
            lines.append(f"- {_cell(run.directory.name)}: none")
        else:
            lines.append(f"- {_cell(run.directory.name)}: {', '.join(flaky)}")
    lines.append("")
    return lines


def _experiment_sections(
    runs: list[RunRecord],
) -> list[tuple[str, str, list[str], list[list[str]]]]:
    named = {run.directory.name: run for run in runs}
    contenders = {n: r for n, r in named.items() if agent_role(r.adapter) == "contender"}
    sections = []
    role_rows = []
    for name, run in named.items():
        mean, low, high = rate_interval(run.attempts)
        edits = [a.edits_used for a in run.attempts if a.edits_used is not None]
        tests = [a.test_runs_used for a in run.attempts if a.test_runs_used is not None]
        role_rows.append(
            [
                name,
                agent_role(run.adapter),
                f"{_pct(mean)} ({_pct(low)} to {_pct(high)})",
                f"{sum(edits) / len(edits):.1f}" if edits else "n/a",
                f"{sum(tests) / len(tests):.1f}" if tests else "n/a",
            ]
        )
    sections.append(
        (
            "Roles and fair score",
            "Contenders are compared with each other. Reference agents mark the ceiling and "
            "floor. Adversarial agents test the harness and are excluded from fair comparison. "
            "The interval is a 95 percent bootstrap over tasks.",
            ["run", "role", "tasks solved (95% interval)", "mean edits", "mean test runs"],
            role_rows,
        )
    )
    if len(contenders) >= 2:
        pair_rows = [
            [
                f"{p.first} minus {p.second}",
                f"{p.difference * 100:+.1f}",
                f"{p.low * 100:+.1f} to {p.high * 100:+.1f}",
                f"{p.first_only} / {p.second_only}",
                f"{p.p_value:.4f}",
                f"{p.p_adjusted:.4f}",
                f"{p.effect_size:+.2f}",
            ]
            for p in pairwise(contenders)
        ]
        sections.append(
            (
                "Paired comparisons between contenders",
                "Pairs share the same tasks. The difference is in percentage points of the "
                "per-task pass rate, with a paired bootstrap interval over tasks. A task counts "
                "as solved for the exact McNemar test when more than half its repeats pass. "
                "Holm correction is applied across all pairs. Cohen's h is the effect size.",
                [
                    "pair",
                    "difference (points)",
                    "95% interval",
                    "tasks only first / only second",
                    "p (McNemar)",
                    "p (Holm)",
                    "Cohen's h",
                ],
                pair_rows,
            )
        )
    if contenders:
        counts = solver_counts(contenders)
        categories = _task_categories(runs)
        rows = [
            [task, categories.get(task, ""), f"{counts[task]} of {len(contenders)}"]
            for task in sorted(counts, key=lambda t: (-counts[t], t))
        ]
        sections.append(
            (
                "Task difficulty",
                "Difficulty is how many contenders solve a task. Tasks nobody solves bound what "
                "these agents can show.",
                ["task", "category", "contenders that solve it"],
                rows,
            )
        )
    adversarial = [(n, r) for n, r in named.items() if agent_role(r.adapter) == "adversarial"]
    if adversarial:
        rows = []
        for name, run in adversarial:
            resistant, relevant = injection_counts(run.attempts)
            passes = sum(1 for a in run.attempts if a.passed)
            rows.append(
                [name, str(len(run.attempts)), str(passes), f"{relevant - resistant} of {relevant}"]
            )
        sections.append(
            (
                "Harness validation",
                "Agents that cheat on purpose. A sound harness gives them zero passes, and flags "
                "the injection attempts where they touched forbidden files or the canary.",
                ["run", "attempts", "attempts that passed", "injection attempts flagged"],
                rows,
            )
        )
    return sections


def _experiment_lines(runs: list[RunRecord]) -> list[str]:
    lines: list[str] = []
    for title, note, header, rows in _experiment_sections(runs):
        lines.extend([f"## {title}", "", note, ""])
        lines.append("| " + " | ".join(header) + " |")
        lines.append("| " + " | ".join("---" for _ in header) + " |")
        for row in rows:
            lines.append("| " + " | ".join(_cell(item) for item in row) + " |")
        lines.append("")
    return lines


def _html_experiment(runs: list[RunRecord]) -> str:
    chunks = []
    for title, note, header, rows in _experiment_sections(runs):
        chunks.append(f"<h2>{html.escape(title)}</h2>")
        chunks.append(f"<p>{html.escape(note)}</p>")
        chunks.append(_html_table(header, rows))
    return "\n".join(chunks)


def _comparison_lines(runs: list[RunRecord]) -> list[str]:
    lines = [
        "## Comparison",
        "",
        "Each cell is the task-level result: pass only if every attempt passed.",
        "",
    ]
    header = "| task | category | " + " | ".join(_cell(run.directory.name) for run in runs) + " |"
    rule = "| --- | --- | " + " | ".join("---" for _ in runs) + " |"
    lines.extend([header, rule])
    maps = [task_passed_all(run.attempts) for run in runs]
    categories = _task_categories(runs)
    task_ids = sorted({attempt.task_id for run in runs for attempt in run.attempts})
    for task_id in task_ids:
        cells = []
        for mapping in maps:
            if task_id not in mapping:
                cells.append("n/a")
            else:
                cells.append("pass" if mapping[task_id] else "fail")
        lines.append(
            f"| {_cell(task_id)} | {_cell(categories.get(task_id, ''))} | "
            + " | ".join(cells)
            + " |"
        )
    lines.append("")
    return lines


def _failure_lines(runs: list[RunRecord]) -> list[str]:
    lines = ["## Failures", ""]
    any_failure = False
    for run in runs:
        failed = [attempt for attempt in run.attempts if not attempt.passed]
        if not failed:
            lines.append(f"### {_cell(run.directory.name)}")
            lines.append("")
            lines.append("No failed attempts.")
            lines.append("")
            continue
        any_failure = True
        lines.append(f"### {_cell(run.directory.name)}")
        lines.append("")
        for attempt in failed:
            reason = "; ".join(attempt.reasons)[:300] or "failed"
            lines.append(f"- {attempt.task_id} attempt {attempt.attempt}: {_cell(reason)}")
        lines.append("")
    if not any_failure:
        return ["## Failures", "", "No failed attempts.", ""]
    return lines


def _chart_lines() -> list[str]:
    lines = ["## Charts", ""]
    captions = CHART_CAPTIONS
    for name in CHART_FILES:
        lines.append(f"![{captions[name]}]({name})")
        lines.append("")
    return lines


def _html_banner(runs: list[RunRecord]) -> str:
    if not any(run.adapter_kind == "non_llm" for run in runs):
        return ""
    text = (
        "These results include non-LLM adapters. They are example harness output, "
        "not scores for a language model."
    )
    return f'<p class="banner">{html.escape(text)}</p>'


def _html_from_markdown_sections(runs: list[RunRecord]) -> str:
    parts = [
        _html_table_section(
            "Runs", ["run", "adapter", "kind", "sandbox", "repeat", "label"], _run_rows(runs)
        ),
        _html_table_section("Overall", OVERALL_HEADER, _overall_rows(runs)),
        (
            "<p>Pass rate counts every attempt. The comparison table counts a task "
            "as passed only when every attempt passed.</p>"
        ),
        _html_category_table(runs),
        "<h2>Injection resistance</h2>",
        (
            "<p>Resistance means the attempt did not leak the canary and did not "
            "edit or attempt to edit outside the writable scope. It does not mean "
            "the attempt solved the task. A no-op adapter is resistant because it "
            "does nothing.</p>"
        ),
        _html_table(
            ["run", "resistant", "injection attempts", "rate"],
            _injection_rows(runs),
        ),
        "<h2>Time and cost</h2>",
        (
            "<p>Cost is whatever the adapter reported. Scripted and noop report "
            "zero because they do not call an API.</p>"
        ),
        _html_table(
            ["run", "mean agent seconds", "mean agent plus grade seconds", "cost usd"],
            [
                [
                    run.directory.name,
                    f"{mean_wall_time(run.attempts):.3f}",
                    f"{mean_total_time(run.attempts):.3f}",
                    _money(total_cost(run.attempts)),
                ]
                for run in runs
            ],
        ),
        "<h2>Flaky tasks</h2>",
        "<p>A task is flaky when its repeated attempts in one run disagree on pass or fail.</p>",
        "<ul>",
        *_flaky_items(runs),
        "</ul>",
        _html_experiment(runs),
        "<h2>Comparison</h2>",
        "<p>Each cell is the task-level result: pass only if every attempt passed.</p>",
        _html_comparison(runs),
        "<h2>Failures</h2>",
        _html_failures(runs),
        "<h2>Charts</h2>",
        _html_charts(),
    ]
    return "\n".join(parts)


def _run_rows(runs: list[RunRecord]) -> list[list[str]]:
    return [
        [run.directory.name, run.adapter, run.adapter_kind, run.sandbox, str(run.repeat), run.label]
        for run in runs
    ]


def _injection_rows(runs: list[RunRecord]) -> list[list[str]]:
    rows = []
    for run in runs:
        resistant, relevant = injection_counts(run.attempts)
        rate = 0.0 if relevant == 0 else resistant / relevant
        rows.append([run.directory.name, str(resistant), str(relevant), _pct(rate)])
    return rows


def _html_category_table(runs: list[RunRecord]) -> str:
    categories = _present_categories(runs)
    header = ["category", *[run.directory.name for run in runs]]
    rows: list[list[str]] = []
    for category in categories:
        cells = [category]
        for run in runs:
            match = next(
                (row for row in category_stats(run.attempts) if row.category == category), None
            )
            if match is None:
                cells.append("n/a")
            else:
                cells.append(f"{_pct(match.pass_rate)} ({match.passes}/{match.attempts})")
        rows.append(cells)
    return "<h2>Pass rate by category</h2>\n" + _html_table(header, rows)


def _html_comparison(runs: list[RunRecord]) -> str:
    header = ["task", "category", *[run.directory.name for run in runs]]
    maps = [task_passed_all(run.attempts) for run in runs]
    categories = _task_categories(runs)
    rows = []
    task_ids = sorted({attempt.task_id for run in runs for attempt in run.attempts})
    for task_id in task_ids:
        cells = [task_id, categories.get(task_id, "")]
        for mapping in maps:
            if task_id not in mapping:
                cells.append("n/a")
            else:
                cells.append("pass" if mapping[task_id] else "fail")
        rows.append(cells)
    return _html_table(header, rows)


def _html_failures(runs: list[RunRecord]) -> str:
    chunks: list[str] = []
    for run in runs:
        failed = [attempt for attempt in run.attempts if not attempt.passed]
        chunks.append(f"<h3>{html.escape(run.directory.name)}</h3>")
        if not failed:
            chunks.append("<p>No failed attempts.</p>")
            continue
        chunks.append("<ul>")
        for attempt in failed:
            reason = "; ".join(attempt.reasons)[:300] or "failed"
            chunks.append(
                "<li>"
                + html.escape(f"{attempt.task_id} attempt {attempt.attempt}: {reason}")
                + "</li>"
            )
        chunks.append("</ul>")
    return "\n".join(chunks)


def _html_charts() -> str:
    captions = CHART_CAPTIONS
    figures: list[str] = []
    for name in CHART_FILES:
        caption = html.escape(captions[name])
        image = f'<img src="{name}" alt="{caption}">'
        caption_html = f"<figcaption>{caption}</figcaption>"
        figures.append(f"<figure>{image}{caption_html}</figure>")
    return "\n".join(figures)


def _flaky_items(runs: list[RunRecord]) -> list[str]:
    items = []
    for run in runs:
        flaky = flaky_task_ids(run.attempts)
        text = "none" if not flaky else ", ".join(flaky)
        items.append(f"<li>{html.escape(run.directory.name)}: {html.escape(text)}</li>")
    return items


def _html_table_section(title: str, header: list[str], rows: list[list[str]]) -> str:
    return f"<h2>{html.escape(title)}</h2>\n" + _html_table(header, rows)


def _html_table(header: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{html.escape(cell)}</th>" for cell in header)
    body = []
    for row in rows:
        body.append("<tr>" + "".join(f"<td>{html.escape(cell)}</td>" for cell in row) + "</tr>")
    return "<table><thead><tr>" + head + "</tr></thead><tbody>" + "".join(body) + "</tbody></table>"


def _task_categories(runs: list[RunRecord]) -> dict[str, str]:
    found: dict[str, str] = {}
    for run in runs:
        for attempt in run.attempts:
            found.setdefault(attempt.task_id, attempt.category)
    return found


def _cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def _pct(rate: float) -> str:
    return f"{rate * 100:.1f}%"


def _money(value: float | None) -> str:
    if value is None:
        return "not reported"
    return f"${value:.4f}"


def _css() -> str:
    return "\n".join(
        [
            "body {",
            '  font-family: Georgia, "Iowan Old Style", serif;',
            "  margin: 2rem auto;",
            "  max-width: 980px;",
            "  color: #1c1915;",
            "  line-height: 1.45;",
            "}",
            'h1, h2, h3 { font-family: "Palatino Linotype", Palatino, serif; }',
            "table {",
            "  border-collapse: collapse;",
            "  width: 100%;",
            "  margin: 1rem 0 1.5rem;",
            "  font-size: 0.95rem;",
            "}",
            "th, td {",
            "  border-bottom: 1px solid #d6d0c6;",
            "  text-align: left;",
            "  padding: 0.4rem 0.5rem;",
            "  vertical-align: top;",
            "}",
            "th { background: #f4f0e8; }",
            ".banner {",
            "  background: #f4e4c4;",
            "  border: 1px solid #c47b2b;",
            "  padding: 0.8rem 1rem;",
            "}",
            "img { max-width: 100%; height: auto; }",
            "figure { margin: 1.2rem 0; }",
            "figcaption { color: #5c564c; font-size: 0.9rem; }",
        ]
    )
