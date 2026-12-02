from __future__ import annotations

import shlex
from pathlib import Path

from proctor.adapters.base import AgentAdapter
from proctor.models import AgentResult, Task, message_event, tool_call_event, tool_result_event
from proctor.sandbox import Sandbox
from proctor.tools import MAX_SHELL_OUTPUT


class CommandAdapter(AgentAdapter):
    name = "command"
    kind = "external"

    def __init__(self, command: str) -> None:
        self.command = command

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
            timeout_seconds=task.timeout_seconds,
            env={
                "PROCTOR_WORKDIR": sandbox.command_workdir(),
                "PROCTOR_PROMPT_FILE": sandbox.command_prompt_file(prompt_path),
                "PYTHONPATH": sandbox.command_workdir(),
            },
            stdin=task.prompt,
            prompt_file=prompt_path,
        )
        output = (result.stdout + result.stderr)[:MAX_SHELL_OUTPUT]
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
