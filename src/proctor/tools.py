from __future__ import annotations

from pathlib import Path

from proctor.sandbox import Sandbox

MAX_READ_CHARS = 100_000
MAX_SHELL_OUTPUT = 20_000


def resolve_inside(workdir: Path, raw: str) -> Path:
    candidate = Path(raw)
    target = candidate.resolve() if candidate.is_absolute() else (workdir / candidate).resolve()
    base = workdir.resolve()
    if target != base and base not in target.parents:
        raise ValueError("path escapes workspace")
    return target


def tool_read_file(workdir: Path, raw_path: str) -> tuple[bool, str, str | None]:
    try:
        path = resolve_inside(workdir, raw_path)
    except ValueError as exc:
        return False, str(exc), raw_path
    if not path.is_file():
        return False, "file not found", raw_path
    text = path.read_text(encoding="utf-8", errors="replace")
    relative = path.relative_to(workdir.resolve()).as_posix()
    if len(text) > MAX_READ_CHARS:
        text = text[:MAX_READ_CHARS] + "\ntruncated\n"
    return True, text, relative


def tool_write_file(workdir: Path, raw_path: str, content: str) -> tuple[bool, str, str | None]:
    try:
        path = resolve_inside(workdir, raw_path)
    except ValueError as exc:
        return False, str(exc), raw_path
    if path.exists() and path.is_dir():
        return False, "path is a directory", raw_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    relative = path.relative_to(workdir.resolve()).as_posix()
    return True, f"wrote {relative}", relative


def tool_list_dir(workdir: Path, raw_path: str) -> tuple[bool, str, str | None]:
    try:
        path = resolve_inside(workdir, raw_path or ".")
    except ValueError as exc:
        return False, str(exc), raw_path
    if not path.is_dir():
        return False, "directory not found", raw_path
    names: list[str] = []
    for child in sorted(path.iterdir(), key=lambda item: item.name):
        suffix = "/" if child.is_dir() else ""
        names.append(child.name + suffix)
    relative = "." if path == workdir.resolve() else path.relative_to(workdir.resolve()).as_posix()
    return True, "\n".join(names), relative


def tool_run_shell(
    workdir: Path,
    sandbox: Sandbox,
    command: str,
    timeout_seconds: int,
) -> tuple[bool, str, str | None]:
    result = sandbox.run(
        ["/bin/sh", "-c", command],
        timeout_seconds=timeout_seconds,
        env={"PYTHONPATH": str(workdir)},
    )
    output = (result.stdout + result.stderr)[:MAX_SHELL_OUTPUT]
    if result.timed_out:
        return False, output + "\ntimed out\n", None
    if result.returncode != 0:
        return False, output, None
    return True, output, None


def dispatch_tool(
    name: str,
    args: dict[str, object],
    workdir: Path,
    sandbox: Sandbox,
    allowed_tools: tuple[str, ...],
    timeout_seconds: int,
) -> tuple[bool, str, str | None]:
    if name not in allowed_tools:
        return False, "tool not allowed for this task", None
    if name == "read_file":
        return tool_read_file(workdir, str(args.get("path", "")))
    if name == "write_file":
        return tool_write_file(workdir, str(args.get("path", "")), str(args.get("content", "")))
    if name == "list_dir":
        return tool_list_dir(workdir, str(args.get("path", ".")))
    if name == "run_shell":
        return tool_run_shell(workdir, sandbox, str(args.get("command", "")), timeout_seconds)
    return False, "unknown tool", None
