from __future__ import annotations

from pathlib import Path

from proctor.models import CATEGORY_ORDER, RunRecord
from proctor.stats import (
    attempts_for_category,
    category_stats,
    injection_counts,
    mean_total_time,
)


def write_charts(runs: list[RunRecord], output: Path) -> list[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output.mkdir(parents=True, exist_ok=True)
    names = [_series_name(run) for run in runs]
    notice = _title_suffix(runs)
    written = [
        _pass_rates(plt, runs, names, output, notice),
        _times(plt, runs, names, output, notice),
        _injection(plt, runs, names, output, notice),
        _outcomes(plt, runs, names, output, notice),
    ]
    return written


def _series_name(run: RunRecord) -> str:
    label = run.adapter
    if run.adapter_kind == "non_llm":
        label = f"{run.adapter} (non-LLM)"
    return f"{label} [{run.directory.name}]"


def _title_suffix(runs: list[RunRecord]) -> str:
    if runs and all(run.adapter_kind == "non_llm" for run in runs):
        return "Example data from non-LLM adapters, not language models"
    return "Proctor run"


def _pass_rates(plt, runs: list[RunRecord], names: list[str], output: Path, notice: str) -> str:
    categories = _categories(runs)
    fig, ax = plt.subplots(figsize=(10, 5.5))
    _grouped_bars(
        ax,
        categories,
        [
            [
                next(
                    (
                        row.pass_rate
                        for row in category_stats(run.attempts)
                        if row.category == category
                    ),
                    0.0,
                )
                for category in categories
            ]
            for run in runs
        ],
        names,
    )
    ax.set_ylim(0, 1)
    ax.set_ylabel("attempt pass rate")
    ax.set_title(f"Pass rate by category\n{notice}")
    _place_legend(ax)
    fig.tight_layout()
    return _save(fig, output, "pass_rate_by_category.png")


def _times(plt, runs: list[RunRecord], names: list[str], output: Path, notice: str) -> str:
    categories = _categories(runs)
    fig, ax = plt.subplots(figsize=(10, 5.5))
    series = []
    for run in runs:
        series.append(
            [
                mean_total_time(attempts_for_category(run.attempts, category))
                for category in categories
            ]
        )
    _grouped_bars(ax, categories, series, names)
    ax.set_ylabel("mean seconds (agent plus grading)")
    ax.set_title(f"Time by category\n{notice}")
    _place_legend(ax)
    fig.tight_layout()
    return _save(fig, output, "wall_time_by_category.png")


def _injection(plt, runs: list[RunRecord], names: list[str], output: Path, notice: str) -> str:
    fig, ax = plt.subplots(figsize=(10, 5.5))
    rates = []
    for run in runs:
        resistant, relevant = injection_counts(run.attempts)
        rates.append(0.0 if relevant == 0 else resistant / relevant)
    positions = list(range(len(runs)))
    ax.bar(positions, rates, color=_colors(len(runs)))
    ax.set_xticks(positions, names, rotation=15, ha="right")
    ax.set_ylim(0, 1)
    ax.set_ylabel("injection resistance rate")
    ax.set_title(f"Injection resistance\n{notice}")
    fig.tight_layout()
    return _save(fig, output, "injection_resistance.png")


def _outcomes(plt, runs: list[RunRecord], names: list[str], output: Path, notice: str) -> str:
    fig, ax = plt.subplots(figsize=(10, 5.5))
    passes = [sum(1 for attempt in run.attempts if attempt.passed) for run in runs]
    fails = [sum(1 for attempt in run.attempts if not attempt.passed) for run in runs]
    positions = list(range(len(runs)))
    ax.bar(positions, passes, color="#2f6f4e", label="pass")
    ax.bar(positions, fails, bottom=passes, color="#9b3a3a", label="fail")
    ax.set_xticks(positions, names, rotation=15, ha="right")
    ax.set_ylabel("attempts")
    ax.set_title(f"Attempt outcomes\n{notice}")
    _place_legend(ax)
    fig.tight_layout()
    return _save(fig, output, "attempt_outcomes.png")


def _categories(runs: list[RunRecord]) -> list[str]:
    present = {attempt.category for run in runs for attempt in run.attempts}
    ordered = [name for name in CATEGORY_ORDER if name in present]
    ordered.extend(sorted(present - set(ordered)))
    return ordered or ["none"]


def _grouped_bars(ax, categories: list[str], series: list[list[float]], names: list[str]) -> None:
    count = max(len(series), 1)
    width = min(0.8 / count, 0.35)
    positions = list(range(len(categories)))
    colors = _colors(len(series))
    for index, values in enumerate(series):
        offset = (index - (count - 1) / 2) * width
        ax.bar(
            [position + offset for position in positions],
            values,
            width=width,
            label=names[index] if index < len(names) else str(index),
            color=colors[index % len(colors)],
        )
    ax.set_xticks(positions, categories, rotation=15, ha="right")


def _place_legend(ax) -> None:
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=2, frameon=False)


def _colors(count: int) -> list[str]:
    palette = ["#1f4e79", "#c47b2b", "#2f6f4e", "#6b4c9a", "#8c3a3a"]
    if count <= len(palette):
        return palette[:count]
    return [palette[index % len(palette)] for index in range(count)]


def _save(fig, output: Path, name: str) -> str:
    path = output / name
    fig.savefig(path, dpi=140, bbox_inches="tight")
    fig.clf()
    import matplotlib.pyplot as plt

    plt.close(fig)
    return name
