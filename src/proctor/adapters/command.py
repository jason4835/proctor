from __future__ import annotations

import shlex
from pathlib import Path

from proctor.adapters.base import AgentAdapter
from proctor.baselines.budget import Budget
from proctor.models import AgentResult, Task, message_event, tool_call_event, tool_result_event
from proctor.sandbox import Sandbox


class CommandAdapter(AgentAdapter):
    name = "command"
    kind = "external"

    def __init__(self, command: str, budget: Budget | None = None, seed: int = 0) -> None:
        self.command = command
        self.budget = budget or Budget()
        self.seed = seed

    def settings(self) -> dict[str, object]:
        return {"budget": self.budget.to_dict(), "seed": self.seed, "enforced": "wall time only"}

    def run(self, task: Task, workdir: Path, sandbox: Sandbox) -> AgentResult:
        prompt_path = workdir.parent / "prompt.txt"
        prompt_path.write_text(task.prompt, encoding="utf-8")
        rendered = self.command.replace("{workdir}", shlex.quote(sandbox.command_workdir()))
        rendered = rendered.replace(
            "{prompt_file}", shlex.quote(sandbox.command_prompt_file(prompt_path))
        )
        events = [
            message_event("system", "command adapter starting the configured CLI"),
            tool_call_event("run_shell", {"command": rendered}),
        ]
        result = sandbox.run(
            ["/bin/sh", "-c", rendered],
            timeout_seconds=min(task.timeout_seconds, int(self.budget.max_seconds)),
            env={
                "PROCTOR_MAX_EDITS": str(self.budget.max_edits),
                "PROCTOR_MAX_TEST_RUNS": str(self.budget.max_test_runs),
                "PROCTOR_MAX_SECONDS": str(self.budget.max_seconds),
                "PROCTOR_SEED": str(self.seed),
                "PROCTOR_WORKDIR": sandbox.command_workdir(),
                "PROCTOR_PROMPT_FILE": sandbox.command_prompt_file(prompt_path),
                "PYTHONPATH": sandbox.command_workdir(),
            },
            stdin=task.prompt,
            prompt_file=prompt_path,
        )
        output = result.stdout + result.stderr
        events.append(
            tool_result_event("run_shell", result.returncode == 0 and not result.timed_out, output)
        )
        if result.timed_out:
            events.append(message_event("assistant", "The command timed out."))
        else:
            events.append(message_event("assistant", "The command finished."))
        return AgentResult(
            transcript=events,
            input_tokens=None,
            output_tokens=None,
            cost_usd=None,
            timed_out=result.timed_out,
        )
