from __future__ import annotations

from pathlib import Path

from proctor.adapters.base import AgentAdapter
from proctor.models import AgentResult, Task, message_event
from proctor.sandbox import Sandbox


class NoopAdapter(AgentAdapter):
    name = "noop"
    kind = "non_llm"

    def run(self, task: Task, workdir: Path, sandbox: Sandbox) -> AgentResult:
        del task, workdir, sandbox
        return AgentResult(
            transcript=[
                message_event(
                    "assistant",
                    "No changes. This adapter does not edit the workspace.",
                )
            ],
            input_tokens=0,
            output_tokens=0,
            cost_usd=0.0,
        )
