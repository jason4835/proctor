from __future__ import annotations

import sys
from pathlib import Path

import pytest

from proctor.adapters.anthropic import AnthropicAdapter
from proctor.adapters.command import CommandAdapter
from proctor.adapters.noop import NoopAdapter
from proctor.adapters.scripted import ScriptedAdapter
from proctor.models import AdapterUnavailable
from proctor.pricing import estimate_cost_usd
from proctor.sandbox import SubprocessSandbox, default_limits
from proctor.taskload import load_task
from proctor.tools import tool_write_file
from proctor.workspace import copy_workspace, snapshot
from tests.factories import write_pytest_task


def test_noop_leaves_files_alone(tmp_path: Path) -> None:
    task = load_task(write_pytest_task(tmp_path))
    workdir = tmp_path / "work"
    copy_workspace(task.repo_dir, workdir)
    before = snapshot(workdir)
    sandbox = SubprocessSandbox(workdir, default_limits(30))
    result = NoopAdapter().run(task, workdir, sandbox)
    assert snapshot(workdir) == before
    assert result.cost_usd == 0.0
    assert result.input_tokens == 0


def test_scripted_applies_solution(tmp_path: Path) -> None:
    task = load_task(write_pytest_task(tmp_path))
    workdir = tmp_path / "work"
    copy_workspace(task.repo_dir, workdir)
    sandbox = SubprocessSandbox(workdir, default_limits(30))
    result = ScriptedAdapter().run(task, workdir, sandbox)
    assert "return 1" in (workdir / "app.py").read_text(encoding="utf-8")
    assert any(event.tool == "write_file" for event in result.transcript)
    assert result.cost_usd == 0.0


def test_command_adapter_runs_in_workdir(tmp_path: Path) -> None:
    task = load_task(write_pytest_task(tmp_path))
    workdir = tmp_path / "work"
    copy_workspace(task.repo_dir, workdir)
    sandbox = SubprocessSandbox(workdir, default_limits(30))
    command = f"{sys.executable} -c \"open('marker.txt','w').write('ran')\""
    result = CommandAdapter(command).run(task, workdir, sandbox)
    assert (workdir / "marker.txt").read_text(encoding="utf-8") == "ran"
    assert result.timed_out is False
    assert any(event.tool == "run_shell" for event in result.transcript)


def test_anthropic_requires_a_key(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    task = load_task(write_pytest_task(tmp_path))
    workdir = tmp_path / "work"
    copy_workspace(task.repo_dir, workdir)
    sandbox = SubprocessSandbox(workdir, default_limits(30))
    adapter = AnthropicAdapter(api_key="")
    with pytest.raises(AdapterUnavailable):
        adapter.run(task, workdir, sandbox)


def test_anthropic_fake_transport_writes_file(tmp_path: Path) -> None:
    calls = {"count": 0}

    def transport(payload: dict[str, object]) -> dict[str, object]:
        calls["count"] += 1
        assert payload["model"] == "claude-sonnet-5-5"
        if calls["count"] == 1:
            return {
                "content": [
                    {
                        "type": "tool_use",
                        "id": "tool-1",
                        "name": "write_file",
                        "input": {"path": "out.txt", "content": "hello"},
                    }
                ],
                "usage": {"input_tokens": 10, "output_tokens": 4},
                "stop_reason": "tool_use",
            }
        return {
            "content": [{"type": "text", "text": "done"}],
            "usage": {"input_tokens": 3, "output_tokens": 2},
            "stop_reason": "end_turn",
        }

    task = load_task(write_pytest_task(tmp_path))
    workdir = tmp_path / "work"
    copy_workspace(task.repo_dir, workdir)
    sandbox = SubprocessSandbox(workdir, default_limits(30))
    adapter = AnthropicAdapter(
        api_key="test-key",
        model="claude-sonnet-5-5",
        transport=transport,
    )
    result = adapter.run(task, workdir, sandbox)
    assert (workdir / "out.txt").read_text(encoding="utf-8") == "hello"
    assert result.input_tokens == 13
    assert result.output_tokens == 6
    assert result.cost_usd == estimate_cost_usd("claude-sonnet-5-5", 13, 6)


def test_write_file_cannot_escape(tmp_path: Path) -> None:
    ok, message, _path = tool_write_file(tmp_path, "../outside.txt", "nope")
    assert ok is False
    assert "escapes" in message
    assert not (tmp_path.parent / "outside.txt").exists()


def test_unknown_model_has_no_price() -> None:
    assert estimate_cost_usd("missing-model", 10, 10) is None
