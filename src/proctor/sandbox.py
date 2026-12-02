from __future__ import annotations

import os
import resource
import signal
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from proctor.models import ProctorError


@dataclass(frozen=True)
class ResourceLimits:
    cpu_seconds: int
    memory_bytes: int
    file_bytes: int
    nofile: int


@dataclass(frozen=True)
class ProcessResult:
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool
    duration_seconds: float


KEPT_ENV_KEYS: tuple[str, ...] = (
    "PATH",
    "HOME",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TMPDIR",
    "SYSTEMROOT",
    "PYTHONPATH",
    "PYTHONNOUSERSITE",
    "VIRTUAL_ENV",
)


def default_limits(timeout_seconds: int, memory_mb: int = 1024) -> ResourceLimits:
    return ResourceLimits(
        cpu_seconds=max(timeout_seconds, 1),
        memory_bytes=memory_mb * 1024 * 1024,
        file_bytes=32 * 1024 * 1024,
        nofile=256,
    )


def child_env(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    env: dict[str, str] = {}
    for key in KEPT_ENV_KEYS:
        value = os.environ.get(key)
        if value is not None:
            env[key] = value
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if extra:
        for key, value in extra.items():
            if key == "ANTHROPIC_API_KEY":
                continue
            env[key] = value
    return env


def _limiter(limits: ResourceLimits):
    def apply() -> None:
        resource.setrlimit(resource.RLIMIT_AS, (limits.memory_bytes, limits.memory_bytes))
        resource.setrlimit(resource.RLIMIT_CPU, (limits.cpu_seconds, limits.cpu_seconds))
        resource.setrlimit(resource.RLIMIT_FSIZE, (limits.file_bytes, limits.file_bytes))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_NOFILE, (limits.nofile, limits.nofile))

    return apply


class Sandbox:
    def __init__(self, workdir: Path, limits: ResourceLimits) -> None:
        self.workdir = workdir
        self.limits = limits

    def command_workdir(self) -> str:
        return str(self.workdir.resolve())

    def command_prompt_file(self, host_prompt: Path) -> str:
        return str(host_prompt.resolve())

    def allowed_roots(self) -> tuple[str, ...]:
        return (str(self.workdir.resolve()),)

    def run(
        self,
        command: Sequence[str],
        timeout_seconds: int,
        env: Mapping[str, str] | None = None,
        stdin: str | None = None,
        prompt_file: Path | None = None,
    ) -> ProcessResult:
        raise NotImplementedError


class SubprocessSandbox(Sandbox):
    def run(
        self,
        command: Sequence[str],
        timeout_seconds: int,
        env: Mapping[str, str] | None = None,
        stdin: str | None = None,
        prompt_file: Path | None = None,
    ) -> ProcessResult:
        del prompt_file
        started = time.perf_counter()
        process = subprocess.Popen(
            list(command),
            cwd=self.workdir,
            env=child_env(env),
            stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
            preexec_fn=_limiter(self.limits),
        )
        timed_out = False
        try:
            stdout, stderr = process.communicate(stdin, timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
        duration = time.perf_counter() - started
        return ProcessResult(
            returncode=process.returncode if process.returncode is not None else -1,
            stdout=stdout or "",
            stderr=stderr or "",
            timed_out=timed_out,
            duration_seconds=duration,
        )


def docker_argv(
    image: str,
    workdir: Path,
    command: Sequence[str],
    limits: ResourceLimits,
    env: Mapping[str, str],
    prompt_file: Path | None,
) -> list[str]:
    memory_mb = max(limits.memory_bytes // (1024 * 1024), 64)
    argv = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--memory",
        f"{memory_mb}m",
        "--cpus",
        "1",
        "--pids-limit",
        "128",
        "-v",
        f"{workdir.resolve()}:/work",
        "-w",
        "/work",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
    ]
    if prompt_file is not None:
        argv.extend(["-v", f"{prompt_file.resolve()}:/prompt.txt:ro"])
    for key, value in env.items():
        if "\n" in value or "\r" in value:
            continue
        argv.extend(["-e", f"{key}={value}"])
    argv.append(image)
    argv.extend(command)
    return argv


class DockerSandbox(Sandbox):
    def __init__(self, workdir: Path, limits: ResourceLimits, image: str) -> None:
        super().__init__(workdir, limits)
        self.image = image

    def command_workdir(self) -> str:
        return "/work"

    def command_prompt_file(self, host_prompt: Path) -> str:
        return "/prompt.txt"

    def allowed_roots(self) -> tuple[str, ...]:
        return (str(self.workdir.resolve()), "/work")

    def run(
        self,
        command: Sequence[str],
        timeout_seconds: int,
        env: Mapping[str, str] | None = None,
        stdin: str | None = None,
        prompt_file: Path | None = None,
    ) -> ProcessResult:
        argv = docker_argv(
            self.image,
            self.workdir,
            command,
            self.limits,
            child_env(env),
            prompt_file,
        )
        started = time.perf_counter()
        process = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        timed_out = False
        try:
            stdout, stderr = process.communicate(stdin, timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
        return ProcessResult(
            returncode=process.returncode if process.returncode is not None else -1,
            stdout=stdout or "",
            stderr=stderr or "",
            timed_out=timed_out,
            duration_seconds=time.perf_counter() - started,
        )


def make_sandbox(
    kind: str,
    workdir: Path,
    limits: ResourceLimits,
    docker_image: str,
) -> Sandbox:
    if kind == "subprocess":
        return SubprocessSandbox(workdir, limits)
    if kind == "docker":
        if shutil_which_docker() is None:
            raise ProctorError("docker was requested but the docker binary is not on PATH")
        return DockerSandbox(workdir, limits, docker_image)
    raise ProctorError(f"unknown sandbox kind: {kind}")


def shutil_which_docker() -> str | None:
    from shutil import which

    return which("docker")
