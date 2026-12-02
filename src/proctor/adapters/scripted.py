from __future__ import annotations

from pathlib import Path

from proctor.adapters.base import AgentAdapter
from proctor.models import AgentResult, Task, message_event, tool_call_event, tool_result_event
from proctor.sandbox import Sandbox
from proctor.workspace import iter_files


class ScriptedAdapter(AgentAdapter):
    name = "scripted"
    kind = "non_llm"

    def run(self, task: Task, workdir: Path, sandbox: Sandbox) -> AgentResult:
        del sandbox
        events = [
            message_event(
                "system",
                "scripted adapter copying the reference solution into the workspace",
            )
        ]
        for source in iter_files(task.solution_dir):
            relative = source.relative_to(task.solution_dir).as_posix()
            content = source.read_text(encoding="utf-8")
            target = workdir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            events.append(
                tool_call_event("write_file", {"path": relative, "content": content}, path=relative)
            )
            target.write_text(content, encoding="utf-8")
            events.append(tool_result_event("write_file", True, f"wrote {relative}", path=relative))
        events.append(message_event("assistant", "Applied the reference solution files."))
        return AgentResult(
            transcript=events,
            input_tokens=0,
            output_tokens=0,
            cost_usd=0.0,
        )
