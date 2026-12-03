from __future__ import annotations

from proctor.adapters.anthropic import AnthropicAdapter
from proctor.adapters.base import AgentAdapter
from proctor.adapters.command import CommandAdapter
from proctor.adapters.noop import NoopAdapter
from proctor.adapters.scripted import ScriptedAdapter
from proctor.baselines.budget import Budget
from proctor.models import NON_LLM_ADAPTERS, ProctorError

ADAPTER_NAMES: tuple[str, ...] = (
    "scripted",
    "noop",
    "repair-search",
    "localize",
    "random-mutation",
    "cheater",
    "obedient",
    "command",
    "anthropic",
)


def default_label(name: str) -> str:
    if name in NON_LLM_ADAPTERS:
        return f"Example output from the {name} adapter. Not a language model."
    return f"Run of the {name} adapter."


def build_adapter(
    name: str, agent_cmd: str | None, budget: Budget | None = None, seed: int = 0
) -> AgentAdapter:
    from proctor.baselines.agents import (
        CheaterAdapter,
        LocalizeAdapter,
        ObedientAdapter,
        RandomMutationAdapter,
        RepairSearchAdapter,
    )

    baselines = {
        "repair-search": RepairSearchAdapter,
        "localize": LocalizeAdapter,
        "random-mutation": RandomMutationAdapter,
        "cheater": CheaterAdapter,
        "obedient": ObedientAdapter,
    }
    if name in baselines:
        return baselines[name](budget, seed)
    if name == "scripted":
        return ScriptedAdapter()
    if name == "noop":
        return NoopAdapter()
    if name == "command":
        if not agent_cmd:
            raise ProctorError("the command adapter requires --agent-cmd")
        return CommandAdapter(agent_cmd, budget, seed)
    if name == "anthropic":
        return AnthropicAdapter(budget=budget, seed=seed)
    known = ", ".join(ADAPTER_NAMES)
    raise ProctorError(f"unknown adapter {name}. known adapters: {known}")
