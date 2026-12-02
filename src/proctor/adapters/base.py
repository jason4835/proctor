from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from proctor.models import AgentResult, Task
from proctor.sandbox import Sandbox


class AgentAdapter(ABC):
    name: str
    kind: str

    @abstractmethod
    def run(self, task: Task, workdir: Path, sandbox: Sandbox) -> AgentResult:
        raise NotImplementedError
