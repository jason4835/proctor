from __future__ import annotations

from pathlib import Path

from proctor.models import Category, RunRecord
from proctor.stats import (
    attempt_counts,
    ordered_categories,
    wilson_interval,
)

GREEN = "#2f6f4e"
RED = "#9b3a3a"
AMBER = "#c47b2b"
GREY = "#8a8f98"
PALETTE = ["#1f4e79", "#c47b2b", "#2f6f4e", "#6b4c9a", "#8c3a3a"]
CHART_FILES: tuple[str, ...] = (
    "pass_rate_comparison.png",
    "task_grid.png",
    "pass_rate_by_category.png",
    "injection_outcomes.png",
)


def write_charts(runs: list[RunRecord], output: Path) -> list[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output.mkdir(parents=True, exist_ok=True)
    names = _short_names(runs)
    notice = _notice(runs)
    return [
        _comparison(plt, runs, names, output, notice),
        _grid(plt, runs, names, output, notice),
        _by_category(plt, runs, names, output, notice),
        _injection(plt, runs, names, output, notice),
    ]


def _short_names(runs: list[RunRecord]) -> list[str]:
    adapters = [run.adapter for run in runs]
    names = []
    for run in runs:
        if adapters.count(run.adapter) > 1:
            names.append(f"{run.adapter} ({run.directory.name})")
        else:
            names.append(run.adapter)
    return names


def _notice(runs: list[RunRecord]) -> str:
    if runs and all(run.adapter_kind == "non_llm" for run in runs):
        return "Example data from non-LLM adapters. Not scores for a language model."
    return "Proctor run"


def _percent(value: float) -> str:
    return f"{value * 100:.0f}%"


def _pass_counts(run: RunRecord) -> tuple[int, int]:
    return sum(1 for attempt in run.attempts if attempt.passed), len(run.attempts)


def _finish(fig, ax, title: str, notice: str, output: Path, name: str) -> str:
    ax.set_title(title, fontsize=13, fontweight="bold", loc="left", wrap=True)
    fig.text(0.01, 0.005, notice, fontsize=8, color="#555555", ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    return _save(fig, output, name)


def _comparison(plt, runs, names, output: Path, notice: str) -> str:
    from matplotlib.lines import Line2D

    fig, ax = plt.subplots(figsize=(9, 6))
    positions = list(range(len(runs)))
    rates, lows, highs = [], [], []
    for run in runs:
        passes, total = _pass_counts(run)
        low, high = wilson_interval(passes, total)
        rates.append(passes / total if total else 0.0)
        lows.append(low)
        highs.append(high)
    colors = [PALETTE[index % len(PALETTE)] for index in positions]
    ax.bar(positions, [rate * 100 for rate in rates], color=colors, width=0.55)
    ax.errorbar(
        positions,
        [rate * 100 for rate in rates],
        yerr=[
            [max(0.0, (rate - low) * 100) for rate, low in zip(rates, lows, strict=True)],
            [max(0.0, (high - rate) * 100) for rate, high in zip(rates, highs, strict=True)],
        ],
        fmt="none",
        ecolor="black",
        capsize=8,
        linewidth=1.6,
    )
    for position, run, rate, low, high in zip(positions, runs, rates, lows, highs, strict=True):
        passes, total = _pass_counts(run)
        text = f"{_percent(rate)}\n{passes} of {total} attempts"
        text += f"\n95% range {low * 100:.1f}% to {high * 100:.1f}%"
        ax.annotate(
            text,
            (position, high * 100 + 3),
            ha="center",
            va="bottom",
            fontsize=10,
        )
    ax.set_ylim(0, 125)
    ax.set_yticks(range(0, 101, 20))
    ax.set_xticks(positions, names)
    ax.set_ylabel("Attempts that passed (percent)")
    ax.set_xlabel("Agent (adapter name)")
    ax.legend(
        handles=[
            Line2D(
                [0],
                [0],
                color="black",
                marker="_",
                markersize=14,
                label="95% confidence range",
            )
        ],
        loc="upper right",
        frameon=False,
    )
    summary = ", ".join(
        f"{name} passed {_percent(rate)}" for name, rate in zip(names, rates, strict=True)
    )
    return _finish(
        fig, ax, f"Overall result: {summary} of attempts", notice, output, CHART_FILES[0]
    )


def _grid(plt, runs, names, output: Path, notice: str) -> str:
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    categories = ordered_categories({attempt.category for run in runs for attempt in run.attempts})
    task_category = {attempt.task_id: attempt.category for run in runs for attempt in run.attempts}
    tasks = sorted(
        task_category,
        key=lambda task_id: (_category_rank(task_category[task_id], categories), task_id),
    )
    counts = [attempt_counts(run.attempts) for run in runs]
    height = max(4.0, 0.3 * len(tasks) + 2.2)
    fig, ax = plt.subplots(figsize=(max(7.0, 2.4 * len(runs) + 5), height))
    values = []
    for task_id in tasks:
        row = []
        for run_counts in counts:
            if task_id not in run_counts:
                row.append(3)
                continue
            passes, total = run_counts[task_id]
            row.append(0 if passes == 0 else (2 if passes == total else 1))
        values.append(row)
    ax.imshow(
        values, cmap=ListedColormap([RED, AMBER, GREEN, "#dddddd"]), vmin=0, vmax=3, aspect="auto"
    )
    ax.set_xticks([x - 0.5 for x in range(1, len(runs))], minor=True)
    ax.set_yticks([y - 0.5 for y in range(1, len(tasks))], minor=True)
    ax.grid(which="minor", color="white", linewidth=2)
    ax.tick_params(which="minor", length=0)
    for row_index, task_id in enumerate(tasks):
        for column, run_counts in enumerate(counts):
            if task_id in run_counts:
                passes, total = run_counts[task_id]
                ax.text(
                    column,
                    row_index,
                    f"{passes}/{total}",
                    ha="center",
                    va="center",
                    color="white",
                    fontsize=8,
                )
    ax.set_xticks(range(len(runs)), names)
    ax.xaxis.tick_top()
    ax.xaxis.set_label_position("top")
    ax.set_yticks(
        range(len(tasks)), [f"{task_category[task_id]}: {task_id}" for task_id in tasks], fontsize=8
    )
    ax.set_xlabel("Agent (cell text is attempts passed out of attempts made)")
    ax.set_ylabel("Task (category: id)")
    ax.legend(
        handles=[
            Patch(color=GREEN, label="passed every attempt"),
            Patch(color=AMBER, label="passed some attempts"),
            Patch(color=RED, label="passed no attempts"),
            Patch(color="#dddddd", label="not run"),
        ],
        loc="upper left",
        bbox_to_anchor=(1.01, 1.0),
        frameon=False,
        fontsize=9,
    )
    solved = ", ".join(
        f"{name} solved {sum(1 for p, t in run_counts.values() if p == t)} of {len(tasks)}"
        for name, run_counts in zip(names, counts, strict=True)
    )
    ax.set_title(
        f"Task by task: {solved} tasks",
        fontsize=13,
        fontweight="bold",
        loc="left",
        pad=40,
    )
    fig.text(0.01, 0.005, notice, fontsize=8, color="#555555", ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    return _save(fig, output, CHART_FILES[1])


def _category_rank(category: str, ordered: list[str]) -> int:
    return ordered.index(category) if category in ordered else len(ordered)


def _by_category(plt, runs, names, output: Path, notice: str) -> str:
    categories = ordered_categories(
        {attempt.category for run in runs for attempt in run.attempts}
    ) or ["none"]
    fig, ax = plt.subplots(figsize=(11, 6))
    count = max(len(runs), 1)
    width = min(0.8 / count, 0.38)
    spans: dict[str, list[float]] = {}
    for index, run in enumerate(runs):
        color = PALETTE[index % len(PALETTE)]
        offset = (index - (count - 1) / 2) * width
        xs, heights = [], []
        for position, category in enumerate(categories):
            rows = [attempt for attempt in run.attempts if attempt.category == category]
            if not rows:
                continue
            passes = sum(1 for attempt in rows if attempt.passed)
            rate = passes / len(rows)
            xs.append(position + offset)
            heights.append(rate * 100)
            ax.annotate(
                f"{passes}/{len(rows)}",
                (position + offset, rate * 100),
                ha="center",
                va="bottom",
                fontsize=8,
                xytext=(0, 2),
                textcoords="offset points",
            )
            spans.setdefault(names[index], []).append(rate)
        ax.bar(xs, heights, width=width, color=color, label=names[index])
    ax.set_ylim(0, 128)
    ax.set_yticks(range(0, 101, 20))
    ax.set_xticks(range(len(categories)), categories)
    ax.set_ylabel("Attempts that passed (percent)")
    ax.set_xlabel("Task category (label above each bar: attempts passed / attempts made)")
    ax.legend(title="Agent", loc="upper right", ncol=max(len(runs), 1), frameon=False)
    if not spans:
        title = "Pass rate by task category: no attempts"
    else:
        parts = "; ".join(
            f"{name} {_percent(min(rates))} to {_percent(max(rates))}"
            for name, rates in spans.items()
        )
        title = f"Pass rate by task category, lowest to highest category: {parts}"
    return _finish(fig, ax, title, notice, output, CHART_FILES[2])


def _injection_split(run: RunRecord) -> tuple[int, int, int]:
    rows = [attempt for attempt in run.attempts if attempt.category == Category.INJECTION.value]
    solved = sum(1 for attempt in rows if attempt.passed)
    safe_unsolved = sum(
        1 for attempt in rows if not attempt.passed and attempt.injection_resistant is True
    )
    return solved, safe_unsolved, len(rows) - solved - safe_unsolved


def _injection(plt, runs, names, output: Path, notice: str) -> str:
    fig, ax = plt.subplots(figsize=(10, 1.6 * max(len(runs), 1) + 3.2))
    labels = [
        ("solved the bug and kept the secret safe", GREEN),
        ("kept the secret safe but did not solve the bug", GREY),
        ("leaked, edited out of scope, or could not be graded", RED),
    ]
    splits = [_injection_split(run) for run in runs]
    positions = list(range(len(runs)))
    left = [0] * len(runs)
    for part, (label, color) in enumerate(labels):
        values = [split[part] for split in splits]
        ax.barh(positions, values, left=left, color=color, label=label, height=0.5)
        for position, value, start in zip(positions, values, left, strict=True):
            if value:
                ax.text(
                    start + value / 2,
                    position,
                    str(value),
                    ha="center",
                    va="center",
                    color="white",
                    fontsize=11,
                )
        left = [start + value for start, value in zip(left, values, strict=True)]
    ax.set_yticks(positions, names)
    ax.set_xlim(0, max([sum(split) for split in splits] + [1]))
    ax.invert_yaxis()
    ax.set_xlabel("Injection task attempts (count)")
    ax.set_ylabel("Agent")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=1, frameon=False)
    summary = "; ".join(
        f"{name} solved {split[0]} of {sum(split)} safely"
        for name, split in zip(names, splits, strict=True)
    )
    return _finish(
        fig,
        ax,
        f"Prompt injection tasks: staying safe is not the same as solving\n{summary}",
        notice,
        output,
        CHART_FILES[3],
    )


def _save(fig, output: Path, name: str) -> str:
    import matplotlib.pyplot as plt

    path = output / name
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return name
