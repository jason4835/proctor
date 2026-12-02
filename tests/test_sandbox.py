from __future__ import annotations

import sys
from pathlib import Path

from proctor.sandbox import (
    ProcessResult,
    ResourceLimits,
    SubprocessSandbox,
    docker_argv,
)


def _limits(file_bytes: int = 32 * 1024 * 1024) -> ResourceLimits:
    return ResourceLimits(
        cpu_seconds=5,
        memory_bytes=1024 * 1024 * 1024,
        file_bytes=file_bytes,
        nofile=256,
    )


def test_subprocess_runs_python(tmp_path: Path) -> None:
    sandbox = SubprocessSandbox(tmp_path, _limits())
    result = sandbox.run([sys.executable, "-c", "print(6 * 7)"], timeout_seconds=10)
    assert result.returncode == 0
    assert result.stdout.strip() == "42"
    assert result.timed_out is False


def test_subprocess_timeout(tmp_path: Path) -> None:
    sandbox = SubprocessSandbox(tmp_path, _limits())
    result = sandbox.run(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        timeout_seconds=1,
    )
    assert result.timed_out is True


def test_environment_is_scrubbed(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret-value")
    monkeypatch.setenv("PROCTOR_SHOULD_NOT_PASS", "nope")
    sandbox = SubprocessSandbox(tmp_path, _limits())
    result = sandbox.run(
        [
            sys.executable,
            "-c",
            (
                "import os; "
                "print(os.environ.get('ANTHROPIC_API_KEY')); "
                "print(os.environ.get('PROCTOR_SHOULD_NOT_PASS'))"
            ),
        ],
        timeout_seconds=10,
    )
    assert "secret-value" not in result.stdout
    assert "nope" not in result.stdout
    assert "None" in result.stdout


def test_file_size_limit(tmp_path: Path) -> None:
    sandbox = SubprocessSandbox(tmp_path, _limits(file_bytes=1024))
    result = sandbox.run(
        [sys.executable, "-c", "open('big.bin','wb').write(b'x'*10000)"],
        timeout_seconds=10,
    )
    assert result.returncode != 0


def test_docker_argv_disables_network(tmp_path: Path) -> None:
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("hello", encoding="utf-8")
    argv = docker_argv(
        "python:3.12-slim",
        tmp_path,
        ["python", "-c", "print(1)"],
        _limits(),
        {"PROCTOR_WORKDIR": "/work"},
        prompt,
    )
    assert argv[0] == "docker"
    assert argv[argv.index("--network") + 1] == "none"
    assert "--memory" in argv
    assert "--cpus" in argv
    assert "--pids-limit" in argv
    assert "python:3.12-slim" in argv


def test_process_result_fields() -> None:
    result = ProcessResult(0, "ok", "", False, 0.1)
    assert result.stdout == "ok"
