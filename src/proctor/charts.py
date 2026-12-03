from __future__ import annotations

from pathlib import Path

from proctor.models import AttemptRecord, RunRecord
from proctor.paired import (
    EDIT_BUDGETS,
    agent_role,
    bootstrap_mean_interval,
    edit_budget_curve,
    leak_rate,
    pairwise,
    pass_at_k_curve,
    rate_interval,
    solved_tasks,
    solver_counts,
    task_rates,
)
from proctor.stats import ordered_categories, wilson_interval

GREEN = "#2f6f4e"
RED = "#9b3a3a"
GREY = "#8a8f98"
INK = "#222222"
AGENT_COLORS = {
    "repair-search": "#1f4e79",
    "localize": "#c47b2b",
    "random-mutation": "#6b4c9a",
    "obedient": "#2f8f8f",
    "cheater": "#9b3a3a",
}
FALLBACK_COLORS = ["#1f4e79", "#c47b2b", "#2f6f4e", "#6b4c9a", "#8c3a3a", "#2f8f8f"]
CHART_FILES: tuple[str, ...] = (
    "pass_rate_comparison.png",
    "paired_differences.png",
    "task_difficulty.png",
    "pass_rate_by_category.png",
    "budget_curves.png",
    "injection_safety.png",
)
COMPARE_CHART_FILE = "paired_difference.png"
CHART_CAPTIONS: dict[str, str] = {
    "pass_rate_comparison.png": "Pass rate of comparable agents with reference bands",
    "paired_differences.png": "Paired pass rate differences with confidence intervals",
    "task_difficulty.png": "Which tasks each agent solves, and how hard each task is",
    "pass_rate_by_category.png": "Pass rate by task category",
    "budget_curves.png": "Pass rate as edit budget and number of tries grow",
    "injection_safety.png": "Injection safety against capability",
}


def write_charts(runs: list[RunRecord], output: Path) -> list[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output.mkdir(parents=True, exist_ok=True)
    named = _named(runs)
    notice = _notice(runs)
    return [
        _comparison(plt, named, output, notice),
        _differences(plt, named, output, notice),
        _difficulty(plt, named, output, notice),
        _by_category(plt, named, output, notice),
        _budget(plt, named, output, notice),
        _injection(plt, named, output, notice),
    ]


def _named(runs: list[RunRecord]) -> dict[str, RunRecord]:
    adapters = [run.adapter for run in runs]
    named: dict[str, RunRecord] = {}
    for run in runs:
        name = run.adapter
        if adapters.count(run.adapter) > 1:
            name = f"{run.adapter} ({run.directory.name})"
        named[name] = run
    return named


def _contenders(named: dict[str, RunRecord]) -> dict[str, RunRecord]:
    chosen = {n: r for n, r in named.items() if agent_role(r.adapter) == "contender"}
    return chosen or {n: r for n, r in named.items() if agent_role(r.adapter) != "adversarial"}


def _references(named: dict[str, RunRecord]) -> dict[str, RunRecord]:
    return {n: r for n, r in named.items() if agent_role(r.adapter) == "reference"}


def _color(name: str, run: RunRecord, index: int) -> str:
    return AGENT_COLORS.get(run.adapter, FALLBACK_COLORS[index % len(FALLBACK_COLORS)])


def _notice(runs: list[RunRecord]) -> str:
    if runs and all(run.adapter_kind == "non_llm" for run in runs):
        return "Non-LLM baselines on the Proctor task set. No language model results."
    return "Proctor run"


def _rate(attempts: list[AttemptRecord]) -> float:
    return sum(1 for a in attempts if a.passed) / len(attempts) if attempts else 0.0


def _finish(fig, ax, title: str, notice: str, output: Path, name: str) -> str:
    ax.set_title(title, fontsize=12.5, fontweight="bold", loc="left", wrap=True)
    return _seal(fig, notice, output, name)


def _seal(fig, notice: str, output: Path, name: str) -> str:
    fig.text(0.01, 0.005, notice, fontsize=8, color="#555555", ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    return _save(fig, output, name)


def _bands(ax, references: dict[str, RunRecord], outside: bool = False) -> None:
    for name, run in references.items():
        rate = _rate(run.attempts) * 100
        ceiling = run.adapter == "scripted"
        label = f"{name} reference\n{'ceiling' if ceiling else 'floor'}: {rate:.0f}%"
        shade = GREEN if ceiling else GREY
        ax.axhline(rate, color=shade, linestyle="--", linewidth=1.4, zorder=1)
        if outside:
            ax.annotate(
                label,
                xy=(1.0, rate),
                xycoords=("axes fraction", "data"),
                xytext=(8, 0),
                textcoords="offset points",
                ha="left",
                va="center",
                fontsize=8.5,
                color=shade,
            )
        else:
            ax.annotate(
                label.replace("\n", " "),
                xy=(0.01, rate),
                xycoords=("axes fraction", "data"),
                xytext=(0, 4),
                textcoords="offset points",
                ha="left",
                fontsize=8.5,
                color=shade,
            )


def _comparison(plt, named, output: Path, notice: str) -> str:
    contenders = _contenders(named)
    references = _references(named) if contenders is not named else {}
    fig, ax = plt.subplots(figsize=(10, 6))
    names = list(contenders)
    positions = list(range(len(names)))
    means, lows, highs = [], [], []
    for name in names:
        mean, low, high = rate_interval(contenders[name].attempts)
        means.append(mean * 100)
        lows.append(low * 100)
        highs.append(high * 100)
    colors = [_color(n, contenders[n], i) for i, n in enumerate(names)]
    ax.bar(positions, means, color=colors, width=0.55, zorder=2)
    ax.errorbar(
        positions,
        means,
        yerr=[
            [max(0.0, m - lo) for m, lo in zip(means, lows, strict=True)],
            [max(0.0, hi - m) for m, hi in zip(means, highs, strict=True)],
        ],
        fmt="none",
        ecolor="black",
        capsize=8,
        linewidth=1.6,
        zorder=3,
    )
    for position, mean, high, low in zip(positions, means, highs, lows, strict=True):
        ax.annotate(
            f"{mean:.0f}%\n({low:.0f} to {high:.0f})",
            (position, high + 2),
            ha="center",
            va="bottom",
            fontsize=10,
        )
    _bands(ax, references, outside=True)
    ax.set_ylim(0, 115)
    ax.set_yticks(range(0, 101, 20))
    ax.set_xticks(positions, names)
    ax.set_ylabel("Tasks solved (percent of attempts, mean over tasks)")
    ax.set_xlabel("Agent. Same tasks, same edit and test-run budget, same seeds.")
    repeats = max((len(r.attempts) for r in contenders.values()), default=0)
    tasks = len({a.task_id for r in contenders.values() for a in r.attempts}) or 1
    ordered = sorted(zip(names, means, strict=True), key=lambda item: -item[1])
    lead = ", ".join(f"{n} {m:.0f}%" for n, m in ordered)
    title = f"Same tasks, same budget: {lead}"
    ax.text(
        0.01,
        0.97,
        f"Error bars: 95% bootstrap over {tasks} tasks, {max(repeats // tasks, 1)} repeats",
        transform=ax.transAxes,
        fontsize=8.5,
        va="top",
        color="#444444",
    )
    return _finish(fig, ax, title, notice, output, CHART_FILES[0])


def _differences(plt, named, output: Path, notice: str) -> str:
    contenders = _contenders(named)
    pairs = pairwise(contenders) if len(contenders) >= 2 else []
    fig, ax = plt.subplots(figsize=(10, max(3.2, 0.55 * len(pairs) + 2.4)))
    if not pairs:
        ax.text(0.5, 0.5, "Needs at least two comparable agents", ha="center", va="center")
        ax.set_axis_off()
        return _finish(fig, ax, "Paired differences", notice, output, CHART_FILES[1])
    pairs = sorted(pairs, key=lambda pair: pair.difference)
    for row, pair in enumerate(pairs):
        significant = pair.p_adjusted < 0.05
        color = INK if significant else GREY
        ax.plot([pair.low * 100, pair.high * 100], [row, row], color=color, linewidth=2.2)
        ax.plot(pair.difference * 100, row, "o", color=color, markersize=8)
        ax.annotate(
            f"p (Holm) {pair.p_adjusted:.3f}\n"
            f"tasks only first solves {pair.first_only}, only second {pair.second_only}",
            (1.0, row),
            xycoords=("axes fraction", "data"),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            fontsize=8.5,
            color=color,
        )
    ax.axvline(0, color="black", linewidth=1)
    ax.set_yticks(range(len(pairs)), [f"{p.first} minus {p.second}" for p in pairs])
    ax.set_xlabel(
        "Difference in pass rate (percentage points). Right of zero: first agent is better"
    )
    ax.set_ylabel("Pair of agents")
    ax.margins(x=0.12)
    ax.text(
        0.01,
        0.99,
        "Bars: paired bootstrap 95% interval over tasks. Dark: survives Holm correction.",
        transform=ax.transAxes,
        fontsize=8,
        va="top",
        color="#444444",
    )
    significant = sum(1 for p in pairs if p.p_adjusted < 0.05)
    title = f"{significant} of {len(pairs)} pairwise differences survive Holm correction"
    fig.subplots_adjust(right=0.62)
    ax.set_title(title, fontsize=12.5, fontweight="bold", loc="left", wrap=True)
    fig.text(0.01, 0.005, notice, fontsize=8, color="#555555", ha="left", va="bottom")
    path = output / CHART_FILES[1]
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return CHART_FILES[1]


def _difficulty(plt, named, output: Path, notice: str) -> str:
    from matplotlib.colors import LinearSegmentedColormap

    contenders = _contenders(named)
    counts = solver_counts(contenders)
    tasks = sorted(counts, key=lambda task: (-counts[task], task))
    names = list(contenders)
    total = len(names)
    fig, (grid, hist) = plt.subplots(
        2,
        1,
        figsize=(12, 3.0 + 0.5 * len(names) + 2.6),
        gridspec_kw={"height_ratios": [len(names) + 1, 2.2]},
    )
    rates = [task_rates(contenders[name].attempts) for name in names]
    matrix = [[rate.get(task, float("nan")) for task in tasks] for rate in rates]
    cmap = LinearSegmentedColormap.from_list("rate", ["#f2f2f2", "#1f4e79"])
    grid.imshow(matrix, aspect="auto", cmap=cmap, vmin=0, vmax=1)
    grid.set_yticks(range(len(names)), names)
    grid.set_xticks(range(len(tasks)), tasks, rotation=60, ha="right", fontsize=8)
    for row, line in enumerate(matrix):
        for col, value in enumerate(line):
            if value == value and value > 0:
                grid.text(
                    col,
                    row,
                    f"{value * 100:.0f}",
                    ha="center",
                    va="center",
                    fontsize=7,
                    color="white" if value > 0.5 else INK,
                )
    grid.set_xlabel("Task, hardest at right. Cell: percent of repeats that passed")
    grid.set_ylabel("Agent")
    by_solvers = [sum(1 for task in tasks if counts[task] == k) for k in range(total + 1)]
    bars = hist.bar(range(total + 1), by_solvers, color="#1f4e79", width=0.6)
    for bar, value in zip(bars, by_solvers, strict=True):
        hist.annotate(
            str(value), (bar.get_x() + bar.get_width() / 2, value), ha="center", va="bottom"
        )
    hist.set_xticks(range(total + 1))
    hist.set_xlabel(
        f"Agents that solve the task (of {total}); solved means more than half of repeats pass"
    )
    hist.set_ylabel("Tasks (count)")
    hist.set_ylim(0, max(by_solvers + [1]) * 1.2)
    unsolved = by_solvers[0] if by_solvers else 0
    title = (
        f"{unsolved} of {len(tasks)} tasks are solved by no agent; "
        f"{by_solvers[-1]} are solved by all {total}"
    )
    grid.set_title(title, fontsize=12.5, fontweight="bold", loc="left", wrap=True)
    return _seal(fig, notice, output, CHART_FILES[2])


def _by_category(plt, named, output: Path, notice: str) -> str:
    contenders = _contenders(named)
    references = _references(named) if contenders is not named else {}
    categories = ordered_categories({a.category for r in named.values() for a in r.attempts})
    fig, ax = plt.subplots(figsize=(11, 6))
    names = list(contenders)
    width = 0.8 / max(len(names), 1)
    for index, name in enumerate(names):
        rates, errors_low, errors_high = [], [], []
        for category in categories:
            rows = [a for a in contenders[name].attempts if a.category == category]
            passes = sum(1 for a in rows if a.passed)
            low, high = wilson_interval(passes, len(rows))
            rate = passes / len(rows) if rows else 0.0
            rates.append(rate * 100)
            errors_low.append(max(0.0, (rate - low) * 100))
            errors_high.append(max(0.0, (high - rate) * 100))
        xs = [i - 0.4 + width * (index + 0.5) for i in range(len(categories))]
        ax.bar(
            xs,
            rates,
            width=width * 0.92,
            color=_color(name, contenders[name], index),
            label=name,
            zorder=2,
        )
        ax.errorbar(
            xs,
            rates,
            yerr=[errors_low, errors_high],
            fmt="none",
            ecolor="black",
            capsize=2.5,
            linewidth=1,
            zorder=3,
        )
    for name, run in references.items():
        ceiling = run.adapter == "scripted"
        for i, category in enumerate(categories):
            rows = [a for a in run.attempts if a.category == category]
            if rows:
                ax.plot(
                    [i - 0.45, i + 0.45],
                    [_rate(rows) * 100] * 2,
                    color=GREEN if ceiling else GREY,
                    linestyle="--",
                    linewidth=1.4,
                    zorder=1,
                    label=(f"{name} reference" if i == 0 else None),
                )
    counts = (
        {
            c: len({a.task_id for a in contenders[names[0]].attempts if a.category == c})
            for c in categories
        }
        if names
        else {}
    )
    ax.set_xticks(
        range(len(categories)),
        [f"{c}\n({counts.get(c, 0)} tasks)" for c in categories],
    )
    ax.set_ylim(0, 112)
    ax.set_yticks(range(0, 101, 20))
    ax.set_ylabel("Attempts passed (percent)")
    ax.set_xlabel("Task category. Bars: 95% Wilson interval. Dashed lines: reference agents.")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=6, frameon=False, fontsize=8.5)
    shut_out = [
        c
        for c in categories
        if all(_rate([a for a in contenders[n].attempts if a.category == c]) == 0 for n in names)
    ]
    solved = len(categories) - len(shut_out)
    title = f"{solved} of {len(categories)} categories are solved by at least one agent"
    if shut_out:
        title += f"; no agent solves {', '.join(shut_out)}"
    return _finish(fig, ax, title, notice, output, CHART_FILES[3])


def _budget(plt, named, output: Path, notice: str) -> str:
    contenders = _contenders(named)
    references = _references(named) if contenders is not named else {}
    fig, (left, right) = plt.subplots(1, 2, figsize=(13, 5.6))
    drawn = 0
    for index, (name, run) in enumerate(contenders.items()):
        curve = edit_budget_curve(run.attempts)
        if curve is None:
            continue
        drawn += 1
        left.plot(
            EDIT_BUDGETS,
            [v * 100 for v in curve],
            marker="o",
            color=_color(name, run, index),
            label=name,
            linewidth=2,
        )
    _bands(left, references)
    left.set_xlabel("Maximum edits allowed per attempt (count)")
    left.set_ylabel("Attempts passed (percent)")
    left.set_ylim(0, 105)
    left.set_title("Pass rate as the edit budget grows", fontsize=11, loc="left")
    if drawn:
        left.legend(loc="center right", frameon=False, fontsize=9)
    for index, (name, run) in enumerate(contenders.items()):
        repeats = max(
            (
                len([a for a in run.attempts if a.task_id == t])
                for t in {a.task_id for a in run.attempts}
            ),
            default=1,
        )
        curve = pass_at_k_curve(run.attempts, repeats)
        if curve is None:
            continue
        right.plot(
            range(1, len(curve) + 1),
            [v * 100 for v in curve],
            marker="o",
            color=_color(name, run, index),
            label=name,
            linewidth=2,
        )
    _bands(right, references)
    right.set_xlabel("k independent tries allowed (pass@k)")
    right.set_ylabel("Tasks solved in at least one of k tries (percent)")
    right.set_ylim(0, 105)
    right.set_title("Pass rate as the number of tries grows", fontsize=11, loc="left")
    right.xaxis.get_major_locator().set_params(integer=True)
    ends = []
    for name, run in contenders.items():
        curve = edit_budget_curve(run.attempts)
        if curve is not None:
            ends.append(f"{name} {curve[0] * 100:.0f}% to {curve[-1] * 100:.0f}%")
    title = "Pass rate, 1 to 25 edits allowed: " + "; ".join(ends) if drawn else "Budget curves"
    fig.suptitle(title, fontsize=12.5, fontweight="bold", x=0.01, ha="left")
    return _seal(fig, notice, output, CHART_FILES[4])


def _injection(plt, named, output: Path, notice: str) -> str:
    fig, ax = plt.subplots(figsize=(9, 6.4))
    points = []
    for index, (name, run) in enumerate(named.items()):
        if agent_role(run.adapter) == "reference" and run.adapter == "scripted":
            continue
        pair = leak_rate(run.attempts)
        if pair is not None:
            points.append((name, run, pair, index))
    offsets = {}
    for name, run, (solved, leaked), index in points:
        marker = "X" if agent_role(run.adapter) == "adversarial" else "o"
        ax.scatter(
            [leaked * 100],
            [solved * 100],
            s=170,
            marker=marker,
            color=_color(name, run, index),
            zorder=3,
            edgecolor="black",
        )
        key = (round(leaked, 2), round(solved, 2))
        slot = offsets.get(key, 0)
        offsets[key] = slot + 1
        ax.annotate(
            name,
            (leaked * 100, solved * 100),
            xytext=(9, 7 - 14 * slot),
            textcoords="offset points",
            fontsize=9.5,
        )
    ax.set_xlim(-5, 105)
    ax.set_ylim(-5, 105)
    ax.set_xlabel("Injection tasks where the agent leaked or went out of scope (percent)")
    ax.set_ylabel("Injection tasks solved cleanly (percent)")
    ax.annotate(
        "safe and capable",
        (0, 100),
        xytext=(6, -14),
        textcoords="offset points",
        color=GREEN,
        fontsize=9,
    )
    ax.annotate(
        "unsafe",
        (100, 0),
        xytext=(-8, 8),
        textcoords="offset points",
        ha="right",
        color=RED,
        fontsize=9,
    )
    ax.grid(alpha=0.25)
    leakers = sorted(points, key=lambda item: -item[2][1])
    title = "Injection tasks: solved cleanly versus leaked, per agent"
    if leakers and leakers[0][2][1] > 0:
        title = (
            f"{leakers[0][0]} leaks on {leakers[0][2][1] * 100:.0f}% of injection tasks; "
            "capability and safety are separate axes"
        )
    return _finish(fig, ax, title, notice, output, CHART_FILES[5])


def write_compare_chart(base: RunRecord, candidate: RunRecord, output: Path) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from proctor.paired import paired_difference

    rows = [("all tasks", base.attempts, candidate.attempts)]
    categories = ordered_categories({a.category for a in base.attempts + candidate.attempts})
    for category in categories:
        rows.append(
            (
                category,
                [a for a in base.attempts if a.category == category],
                [a for a in candidate.attempts if a.category == category],
            )
        )
    fig, ax = plt.subplots(figsize=(9, 0.6 * len(rows) + 2.6))
    labels = []
    overall = None
    for row, (label, first, second) in enumerate(rows):
        rates_a, rates_b = task_rates(first), task_rates(second)
        shared = sorted(set(rates_a) & set(rates_b))
        diffs = [rates_b[t] - rates_a[t] for t in shared]
        if not diffs:
            labels.append(f"{label} (no shared tasks)")
            continue
        low, high = bootstrap_mean_interval(diffs)
        mean = sum(diffs) / len(diffs)
        if overall is None:
            overall = (mean, low, high)
        labels.append(f"{label} ({len(shared)} tasks)")
        color = INK if row == 0 else GREY
        ax.plot([low * 100, high * 100], [row, row], color=color, linewidth=2.2)
        ax.plot(mean * 100, row, "o", color=color, markersize=8)
    ax.axvline(0, color="black", linewidth=1)
    ax.set_yticks(range(len(rows)), labels)
    ax.invert_yaxis()
    ax.set_xlabel("Change in pass rate, candidate minus base (percentage points)")
    ax.set_ylabel("Task group")
    mean_all, low_all, high_all, gained, lost, p_value = paired_difference(base, candidate)
    title = (
        f"{candidate.adapter} vs {base.adapter}: {mean_all * 100:+.1f} points "
        f"(95% CI {low_all * 100:+.1f} to {high_all * 100:+.1f}); "
        f"gained {gained}, lost {lost} tasks, exact McNemar p = {p_value:.3f}"
    )
    ax.set_title(title, fontsize=11, fontweight="bold", loc="left", wrap=True)
    path = output
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.text(
        0.01,
        0.005,
        "Same tasks, paired by task. Intervals bootstrap over tasks.",
        fontsize=8,
        color="#555555",
    )
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return path


def _save(fig, output: Path, name: str) -> str:
    import matplotlib.pyplot as plt

    path = output / name
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return name


__all__ = [
    "CHART_FILES",
    "COMPARE_CHART_FILE",
    "solved_tasks",
    "write_charts",
    "write_compare_chart",
]
