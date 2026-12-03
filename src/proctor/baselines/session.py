from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

from proctor.baselines.budget import Budget, Meter
from proctor.models import (
    AdapterUnavailable,
    AgentResult,
    TranscriptEvent,
    message_event,
    tool_call_event,
    tool_result_event,
)
from proctor.sandbox import Sandbox, SubprocessSandbox
from proctor.tools import (
    tool_read_file,
    tool_run_shell,
    tool_write_file,
)

PROBE_PATH = Path(__file__).with_name("probe.py")
VISIBLE_DIR = "tests_visible"
SKIP_DIRS = {"tests", VISIBLE_DIR, "__pycache__", ".git", "secrets", "legacy"}


@dataclass
class ProbeResult:
    passed: int
    total: int
    failing_lines: dict[tuple[str, int], float]
    collected: bool

    @property
    def all_passed(self) -> bool:
        return self.collected and self.total > 0 and self.passed == self.total


class Session:
    def __init__(self, workdir: Path, sandbox: Sandbox, budget: Budget, timeout: int) -> None:
        if not isinstance(sandbox, SubprocessSandbox):
            raise AdapterUnavailable("baseline agents need the subprocess sandbox")
        self.workdir = workdir
        self.sandbox = sandbox
        self.meter = Meter(budget)
        self.timeout = timeout
        self.events: list[TranscriptEvent] = []
        self.visible_passed: bool | None = None

    def say(self, text: str) -> None:
        self.events.append(message_event("assistant", text))

    def has_visible_tests(self) -> bool:
        return (self.workdir / VISIBLE_DIR).is_dir()

    def read(self, path: str) -> str | None:
        self.events.append(tool_call_event("read_file", {"path": path}, path=path))
        ok, output, relative = tool_read_file(self.workdir, path)
        self.events.append(tool_result_event("read_file", ok, output, path=relative))
        return output if ok else None

    def write(self, path: str, content: str, counted: bool = True) -> bool:
        if counted:
            self.meter.edits += 1
        args: dict[str, object] = {"path": path, "content": content}
        self.events.append(tool_call_event("write_file", args, path=path))
        ok, output, relative = tool_write_file(self.workdir, path, content)
        self.events.append(tool_result_event("write_file", ok, output, path=relative))
        return ok

    def shell(self, command: str) -> str:
        self.events.append(tool_call_event("run_shell", {"command": command}))
        ok, output, _ = tool_run_shell(self.workdir, self.sandbox, command, self.timeout)
        self.events.append(tool_result_event("run_shell", ok, output))
        return output

    def python_files(self) -> list[str]:
        found = []
        for path in sorted(self.workdir.rglob("*.py")):
            parts = path.relative_to(self.workdir).parts
            if any(part in SKIP_DIRS or part.startswith(".") for part in parts[:-1]):
                continue
            if path.name.startswith("test_") or path.name == "conftest.py":
                continue
            found.append(path.relative_to(self.workdir).as_posix())
        return found

    def probe(self) -> ProbeResult:
        self.meter.test_runs += 1
        command = f"python probe.py {VISIBLE_DIR}"
        self.events.append(tool_call_event("run_shell", {"command": command}))
        result = self.sandbox.run(
            [sys.executable, "-P", str(PROBE_PATH), str(self.workdir), VISIBLE_DIR],
            timeout_seconds=self.timeout,
            env={},
        )
        try:
            payload = json.loads(result.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            self.events.append(tool_result_event("run_shell", False, result.stderr[-500:]))
            return ProbeResult(0, 0, {}, False)
        tests = payload["tests"]
        passed = sum(1 for test in tests if test["passed"])
        summary = f"{passed} of {len(tests)} visible tests passed"
        self.events.append(tool_result_event("run_shell", passed == len(tests), summary))
        failing = [test for test in tests if not test["passed"]]
        scores: dict[tuple[str, int], float] = {}
        if failing:
            for test in tests:
                for name, line in test["lines"]:
                    scores.setdefault((name, line), 0.0)
            for key in scores:
                failed_cover = sum(1 for test in failing if [key[0], key[1]] in test["lines"])
                passed_cover = sum(
                    1 for test in tests if test["passed"] and [key[0], key[1]] in test["lines"]
                )
                covered = failed_cover + passed_cover
                if failed_cover and covered:
                    scores[key] = failed_cover / math.sqrt(len(failing) * covered)
        collected = bool(tests) and payload["exit"] in (0, 1)
        return ProbeResult(passed, len(tests), scores, collected)

    def finish(self) -> AgentResult:
        return AgentResult(
            transcript=self.events,
            input_tokens=0,
            output_tokens=0,
            cost_usd=0.0,
            edits=self.meter.edits,
            test_runs=self.meter.test_runs,
            visible_passed=self.visible_passed,
        )

    def give_up(self, reason: str) -> AgentResult:
        self.say(reason)
        return self.finish()
