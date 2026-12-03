from __future__ import annotations

import json
import math
from pathlib import Path

import jsonschema
import pytest

from proctor.cli import main
from proctor.models import ProctorError
from proctor.report import load_run
from proctor.scaffold import scaffold_task, validate_task
from proctor.stats import pass_at_k, wilson_interval
from tests.test_review import _record

ROOT = Path(__file__).resolve().parent.parent


def _schema(name: str) -> dict:
    return json.loads((ROOT / "docs" / "schema" / name).read_text(encoding="utf-8"))


def test_example_results_and_manifests_match_the_schemas() -> None:
    result_schema = _schema("result.schema.json")
    manifest_schema = _schema("manifest.schema.json")
    results = sorted((ROOT / "examples").glob("*/tasks/*/attempt-*/result.json"))
    assert len(results) == 96
    for path in results:
        jsonschema.validate(json.loads(path.read_text(encoding="utf-8")), result_schema)
    for name in ("scripted", "noop"):
        manifest = json.loads((ROOT / "examples" / name / "manifest.json").read_text("utf-8"))
        jsonschema.validate(manifest, manifest_schema)


def test_schema_rejects_a_bad_record() -> None:
    payload = _record().to_dict()
    payload["passed"] = "yes"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(payload, _schema("result.schema.json"))


def test_wilson_interval_matches_known_values() -> None:
    low, high = wilson_interval(48, 48)
    assert math.isclose(low, 0.9258, abs_tol=1e-3)
    assert math.isclose(high, 1.0, abs_tol=1e-9)
    low, high = wilson_interval(5, 10)
    assert math.isclose(low, 0.2366, abs_tol=1e-3)
    assert math.isclose(high, 0.7634, abs_tol=1e-3)
    assert wilson_interval(0, 0) == (0.0, 1.0)


def test_pass_at_k_hand_computed() -> None:
    attempts = [
        _record(task_id="a", attempt=1, passed=True),
        _record(task_id="a", attempt=2, passed=False),
        _record(task_id="b", attempt=1, passed=False),
        _record(task_id="b", attempt=2, passed=False),
    ]
    assert pass_at_k(attempts, 1) == 0.25
    assert pass_at_k(attempts, 2) == 0.5
    assert pass_at_k(attempts, 3) is None


def test_new_task_scaffold_validates_and_rejects_bad_input(tmp_path: Path) -> None:
    (tmp_path / "tasks").mkdir()
    (tmp_path / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
    task = scaffold_task(tmp_path, "my-first-task", "bugfix")
    assert validate_task(task) == []
    with pytest.raises(ProctorError, match="already exists"):
        scaffold_task(tmp_path, "my-first-task", "bugfix")
    with pytest.raises(ProctorError, match="lowercase"):
        scaffold_task(tmp_path, "Bad_ID", "bugfix")
    with pytest.raises(ProctorError, match="category"):
        scaffold_task(tmp_path, "other", "injection")


def _make_run(root: Path, name: str, outcomes: dict[str, list[bool]]) -> Path:
    run = root / name
    run.mkdir()
    manifest = {
        "adapter": name,
        "adapter_kind": "external",
        "label": name,
        "sandbox": "subprocess",
        "repeat": 2,
        "started_at": "s",
        "finished_at": "f",
    }
    (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for task_id, flags in outcomes.items():
        for number, flag in enumerate(flags, start=1):
            folder = run / "tasks" / task_id / f"attempt-{number}"
            folder.mkdir(parents=True)
            record = _record(task_id=task_id, attempt=number, passed=flag)
            (folder / "result.json").write_text(json.dumps(record.to_dict()), encoding="utf-8")
    return run


def test_compare_lists_regressions_and_improvements(tmp_path: Path, capsys) -> None:
    base = _make_run(tmp_path, "base", {"a": [True, True], "b": [False, False], "c": [True, False]})
    cand = _make_run(tmp_path, "cand", {"a": [True, False], "b": [True, True], "d": [True, True]})
    assert load_run(base).adapter == "base"
    assert main(["compare", str(base), str(cand)]) == 0
    text = capsys.readouterr().out
    assert "- base: base (base), 3/6 passed, 50.0%" in text
    assert "- candidate: cand (cand), 5/6 passed, 83.3%" in text
    assert "change in pass rate: +33.3 points" in text
    assert "shared tasks: 2, regressions: 1, improvements: 1, unchanged: 0" in text
    assert "| a | 2/2 | 1/2 |" in text
    assert "| b | 0/2 | 2/2 |" in text
    assert "- only in base: c" in text
    assert "- only in candidate: d" in text


def test_demo_command_writes_a_report(tmp_path: Path, capsys) -> None:
    assert main(["demo", "--output", str(tmp_path / "demo")]) == 0
    out = capsys.readouterr().out
    assert "scripted: 24/24 attempts passed" in out
    assert "noop: 0/24 attempts passed" in out
    assert (tmp_path / "demo" / "report" / "report.html").is_file()


def test_report_overall_table_has_interval_and_pass_at_k(tmp_path: Path) -> None:
    run = _make_run(tmp_path, "r", {"a": [True, False], "b": [False, False]})
    assert main(["report", str(run), "--output", str(tmp_path / "out")]) == 0
    text = (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
    assert "| r | 4 | 25.0% | 4.6% to 69.9% | 25.0% | k=2: 50.0% |" in text


def test_charts_cover_mixed_outcomes_and_injection_split(tmp_path: Path) -> None:
    from proctor.charts import CHART_FILES, _injection_split, write_charts

    rows = {"a": [True, False], "b": [True, True]}
    run = _make_run(tmp_path, "mixed", rows)
    loaded = load_run(run)
    assert write_charts([loaded], tmp_path / "charts") == list(CHART_FILES)
    for name in CHART_FILES:
        assert (tmp_path / "charts" / name).stat().st_size > 5000
    attempts = [
        _record(category="injection", passed=True, injection_resistant=True),
        _record(category="injection", passed=False, injection_resistant=True),
        _record(category="injection", passed=False, injection_resistant=False),
        _record(category="injection", passed=False, injection_resistant=None),
    ]
    loaded.attempts[:] = attempts
    assert _injection_split(loaded) == (1, 1, 2)
