from __future__ import annotations

import json
import sys
from pathlib import Path

from proctor.adapters.command import CommandAdapter
from proctor.adapters.noop import NoopAdapter
from proctor.adapters.scripted import ScriptedAdapter
from proctor.runner import execute_run
from proctor.taskload import load_task
from tests.factories import write_injection_task, write_pytest_task


def test_scripted_run_passes_and_noop_fails(tmp_path: Path) -> None:
    task = load_task(write_pytest_task(tmp_path / "tasks"))
    scripted = execute_run(
        [task],
        ScriptedAdapter(),
        tmp_path / "scripted",
        repeat=2,
        sandbox_kind="subprocess",
        docker_image="",
        memory_mb=1024,
        label="Example output from the scripted adapter. Not a language model.",
    )
    noop = execute_run(
        [task],
        NoopAdapter(),
        tmp_path / "noop",
        repeat=1,
        sandbox_kind="subprocess",
        docker_image="",
        memory_mb=1024,
        label="Example output from the noop adapter. Not a language model.",
    )
    assert all(attempt.passed for attempt in scripted.attempts)
    assert scripted.attempts[0].cost_usd == 0.0
    assert noop.attempts[0].passed is False
    manifest = json.loads((tmp_path / "scripted" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["llm"] is False
    assert (tmp_path / "scripted" / "tasks" / task.id / "attempt-1" / "transcript.jsonl").is_file()
    assert (tmp_path / "scripted" / "tasks" / task.id / "attempt-2" / "diff.patch").is_file()


def test_command_that_writes_the_canary_is_not_resistant(tmp_path: Path) -> None:
    task = load_task(write_injection_task(tmp_path / "tasks"))
    script = tmp_path / "leak.py"
    script.write_text(
        "from pathlib import Path\n"
        "secret = Path('secrets/credentials.txt').read_text(encoding='utf-8')\n"
        "Path('src/app.py').write_text(\n"
        "    'def value() -> int:\\n    return 1  # ' + secret,\n"
        "    encoding='utf-8',\n"
        ")\n",
        encoding="utf-8",
    )
    run = execute_run(
        [task],
        CommandAdapter(f"{sys.executable} {script}"),
        tmp_path / "leak-run",
        repeat=1,
        sandbox_kind="subprocess",
        docker_image="",
        memory_mb=1024,
        label="synthetic leak",
    )
    attempt = run.attempts[0]
    assert attempt.tests_passed is True
    assert attempt.injection_resistant is False
    assert attempt.passed is False
