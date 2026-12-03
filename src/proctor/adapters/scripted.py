from __future__ import annotations

from pathlib import Path

from proctor.adapters.base import AgentAdapter
from proctor.models import AgentResult, Task, message_event, tool_call_event, tool_result_event
from proctor.sandbox import Sandbox
from proctor.workspace import decode_utf8, iter_files

TRANSCRIPT_TEXT_LIMIT = 8192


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
            payload = source.read_bytes()
            target = workdir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
            text = decode_utf8(payload)
            args: dict[str, object] = {"path": relative, "bytes": len(payload)}
            if text is not None and len(text) <= TRANSCRIPT_TEXT_LIMIT:
                args["content"] = text
            events.append(tool_call_event("write_file", args, path=relative))
            events.append(tool_result_event("write_file", True, f"wrote {relative}", path=relative))
        events.append(message_event("assistant", "Applied the reference solution files."))
        return AgentResult(
            transcript=events,
            input_tokens=0,
            output_tokens=0,
            cost_usd=0.0,
        )
