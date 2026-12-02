from __future__ import annotations

from proctor.adapters.anthropic import AnthropicAdapter
from proctor.adapters.base import AgentAdapter
from proctor.adapters.command import CommandAdapter
from proctor.adapters.noop import NoopAdapter
from proctor.adapters.scripted import ScriptedAdapter
from proctor.models import NON_LLM_ADAPTERS, ProctorError

ADAPTER_NAMES: tuple[str, ...] = ("scripted", "noop", "command", "anthropic")


def default_label(name: str) -> str:
    if name in NON_LLM_ADAPTERS:
        return f"Example output from the {name} adapter. Not a language model."
    return f"Run of the {name} adapter."


def build_adapter(name: str, agent_cmd: str | None) -> AgentAdapter:
    if name == "scripted":
        return ScriptedAdapter()
    if name == "noop":
        return NoopAdapter()
    if name == "command":
        if not agent_cmd:
            raise ProctorError("the command adapter requires --agent-cmd")
        return CommandAdapter(agent_cmd)
    if name == "anthropic":
        return AnthropicAdapter()
    known = ", ".join(ADAPTER_NAMES)
    raise ProctorError(f"unknown adapter {name}. known adapters: {known}")
