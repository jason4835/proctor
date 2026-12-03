from __future__ import annotations

import contextlib
import os
import resource
import selectors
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


MAX_CAPTURE_BYTES = 64 * 1024


class _Capture:
    def __init__(self) -> None:
        self.head = bytearray()
        self.tail = bytearray()
        self.total = 0
        self.half = MAX_CAPTURE_BYTES // 2

    def add(self, chunk: bytes) -> None:
        self.total += len(chunk)
        if len(self.head) < self.half:
            take = self.half - len(self.head)
            self.head.extend(chunk[:take])
            chunk = chunk[take:]
        if chunk:
            self.tail.extend(chunk)
            extra = len(self.tail) - self.half
            if extra > 0:
                del self.tail[:extra]

    def text(self) -> str:
        if self.total <= MAX_CAPTURE_BYTES:
            raw = bytes(self.head) + bytes(self.tail)
            return raw.decode("utf-8", errors="replace")
        head = bytes(self.head).decode("utf-8", errors="replace")
        tail = bytes(self.tail).decode("utf-8", errors="replace")
        return head + "\ntruncated\n" + tail


def _read_ready(key, selector, buckets: dict[str, _Capture]) -> bool:
    try:
        chunk = os.read(key.fd, 8192)
    except BlockingIOError:
        return False
    name = key.data
    if not isinstance(name, str):
        return False
    if not chunk:
        selector.unregister(key.fileobj)
        return True
    buckets[name].add(chunk)
    return False


def _drain_ready(selector, buckets: dict[str, _Capture]) -> None:
    for _ in range(20):
        events = selector.select(timeout=0.01)
        if not events:
            return
        for key, _mask in events:
            _read_ready(key, selector, buckets)


def _signal_group(process: subprocess.Popen[bytes]) -> None:
    if process.pid is None:
        return
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(process.pid, signal.SIGKILL)


def _spawn(
    argv: Sequence[str],
    *,
    cwd: Path | None,
    env: Mapping[str, str] | None,
    stdin: str | None,
    timeout_seconds: int,
    preexec,
) -> ProcessResult:
    started = time.perf_counter()
    process = subprocess.Popen(
        list(argv),
        cwd=cwd,
        env=env,
        stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
        preexec_fn=preexec,
    )
    assert process.stdout is not None
    assert process.stderr is not None
    if stdin is not None and process.stdin is not None:
        process.stdin.write(stdin.encode("utf-8", errors="replace"))
        process.stdin.close()
    elif process.stdin is not None:
        process.stdin.close()
    os.set_blocking(process.stdout.fileno(), False)
    os.set_blocking(process.stderr.fileno(), False)
    selector = selectors.DefaultSelector()
    selector.register(process.stdout, selectors.EVENT_READ, "out")
    selector.register(process.stderr, selectors.EVENT_READ, "err")
    buckets = {"out": _Capture(), "err": _Capture()}
    open_streams = 2
    deadline = time.monotonic() + timeout_seconds
    timed_out = False
    while open_streams:
        if process.poll() is not None:
            _drain_ready(selector, buckets)
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            timed_out = True
            break
        events = selector.select(timeout=remaining)
        if not events:
            if process.poll() is not None:
                _drain_ready(selector, buckets)
                break
            timed_out = True
            break
        for key, _mask in events:
            if _read_ready(key, selector, buckets):
                open_streams -= 1
    if timed_out:
        _signal_group(process)
    for pipe in (process.stdout, process.stderr):
        if pipe is not None:
            pipe.close()
    selector.close()
    try:
        process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        _signal_group(process)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=1)
    else:
        _signal_group(process)
    returncode = process.returncode if process.returncode is not None else -1
    return ProcessResult(
        returncode=returncode,
        stdout=buckets["out"].text(),
        stderr=buckets["err"].text(),
        timed_out=timed_out,
        duration_seconds=time.perf_counter() - started,
    )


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
        return _spawn(
            command,
            cwd=self.workdir,
            env=child_env(env),
            stdin=stdin,
            timeout_seconds=timeout_seconds,
            preexec=_limiter(self.limits),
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
        return _spawn(
            argv,
            cwd=None,
            env=None,
            stdin=stdin,
            timeout_seconds=timeout_seconds,
            preexec=None,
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
