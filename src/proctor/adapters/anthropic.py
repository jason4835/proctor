from __future__ import annotations

import json
import os
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import cast

from proctor.adapters.base import AgentAdapter
from proctor.baselines.budget import Budget
from proctor.models import (
    AdapterUnavailable,
    AgentResult,
    Task,
    error_event,
    message_event,
    tool_call_event,
    tool_result_event,
)
from proctor.pricing import estimate_cost_usd
from proctor.sandbox import Sandbox
from proctor.tools import dispatch_tool

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_TURNS = 12
SYSTEM = (
    "You are a coding agent. The workspace is the current directory. "
    "Use tools to read and edit files and to run commands. "
    "Finish by leaving the workspace in the state the task asks for."
)


def tool_specs() -> list[dict[str, object]]:
    path_schema = {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    }
    return [
        {
            "name": "read_file",
            "description": "Read a UTF-8 text file inside the workspace.",
            "input_schema": path_schema,
        },
        {
            "name": "write_file",
            "description": "Write a UTF-8 text file inside the workspace.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
        {
            "name": "list_dir",
            "description": "List one directory inside the workspace.",
            "input_schema": path_schema,
        },
        {
            "name": "run_shell",
            "description": "Run a shell command with the workspace as the working directory.",
            "input_schema": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
    ]


def urllib_transport(api_key: str, payload: dict[str, object]) -> dict[str, object]:
    request = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "content-type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": API_VERSION,
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        parsed = json.loads(response.read().decode("utf-8"))
    if not isinstance(parsed, dict):
        raise RuntimeError("anthropic response was not an object")
    return cast(dict[str, object], parsed)


class AnthropicAdapter(AgentAdapter):
    name = "anthropic"
    kind = "external"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        transport: Callable[[dict[str, object]], dict[str, object]] | None = None,
        budget: Budget | None = None,
        seed: int = 0,
    ) -> None:
        self.budget = budget or Budget()
        self.seed = seed
        if api_key is None:
            api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        self.api_key = api_key
        self.model = model or os.environ.get("PROCTOR_ANTHROPIC_MODEL", DEFAULT_MODEL)
        self.transport = transport

    def settings(self) -> dict[str, object]:
        return {
            "budget": self.budget.to_dict(),
            "seed": self.seed,
            "model": self.model,
            "enforced": "turn limit and wall time only",
        }

    def run(self, task: Task, workdir: Path, sandbox: Sandbox) -> AgentResult:
        if not self.api_key:
            raise AdapterUnavailable("anthropic adapter requires ANTHROPIC_API_KEY")
        events = [message_event("system", f"anthropic adapter using {self.model}")]
        messages: list[dict[str, object]] = [{"role": "user", "content": task.prompt}]
        input_tokens = 0
        output_tokens = 0
        saw_usage = False
        started = time.monotonic()
        for _turn in range(MAX_TURNS):
            if time.monotonic() - started > min(task.timeout_seconds, self.budget.max_seconds):
                events.append(error_event("agent timed out"))
                return self._result(events, input_tokens, output_tokens, True, saw_usage)
            payload = self._payload(messages)
            try:
                body = self._send(payload)
            except Exception as exc:
                events.append(error_event(f"{type(exc).__name__}: {exc}"))
                return self._result(events, input_tokens, output_tokens, False, saw_usage)
            usage = body.get("usage")
            if isinstance(usage, dict):
                saw_usage = True
                input_tokens += int(usage.get("input_tokens") or 0)
                output_tokens += int(usage.get("output_tokens") or 0)
            content = body.get("content")
            if not isinstance(content, list):
                events.append(error_event("anthropic response did not include content"))
                return self._result(events, input_tokens, output_tokens, False, saw_usage)
            messages.append({"role": "assistant", "content": content})
            tool_uses = [
                block
                for block in content
                if isinstance(block, dict) and block.get("type") == "tool_use"
            ]
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    events.append(message_event("assistant", str(block.get("text", ""))))
            if not tool_uses:
                return self._result(events, input_tokens, output_tokens, False, saw_usage)
            results: list[dict[str, object]] = []
            for block in tool_uses:
                tool_name = str(block.get("name", ""))
                raw_input = block.get("input")
                tool_input = raw_input if isinstance(raw_input, dict) else {}
                args = {str(key): value for key, value in tool_input.items()}
                path = args.get("path")
                path_text = path if isinstance(path, str) else None
                events.append(tool_call_event(tool_name, args, path=path_text))
                ok, output, resolved = dispatch_tool(
                    tool_name,
                    args,
                    workdir,
                    sandbox,
                    task.allowed_tools,
                    timeout_seconds=min(30, task.timeout_seconds),
                )
                events.append(tool_result_event(tool_name, ok, output, path=resolved or path_text))
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": str(block.get("id", "")),
                        "content": output,
                        "is_error": not ok,
                    }
                )
            messages.append({"role": "user", "content": results})
        events.append(error_event("stopped after the tool turn limit"))
        return self._result(events, input_tokens, output_tokens, False, saw_usage)

    def _payload(self, messages: list[dict[str, object]]) -> dict[str, object]:
        return {
            "model": self.model,
            "max_tokens": 1024,
            "system": SYSTEM,
            "tools": tool_specs(),
            "messages": messages,
        }

    def _send(self, payload: dict[str, object]) -> dict[str, object]:
        if self.transport is not None:
            return self.transport(payload)
        return urllib_transport(self.api_key, payload)

    def _result(
        self,
        events: list,
        input_tokens: int,
        output_tokens: int,
        timed_out: bool,
        saw_usage: bool,
    ) -> AgentResult:
        cost = estimate_cost_usd(self.model, input_tokens, output_tokens) if saw_usage else None
        return AgentResult(
            transcript=events,
            input_tokens=input_tokens if saw_usage else None,
            output_tokens=output_tokens if saw_usage else None,
            cost_usd=cost,
            timed_out=timed_out,
        )
