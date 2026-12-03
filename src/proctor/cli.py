from __future__ import annotations

import argparse
import sys
from pathlib import Path

from proctor import __version__
from proctor.adapters import build_adapter, default_label
from proctor.commentcheck import scan_project
from proctor.models import ProctorError
from proctor.report import load_run, write_report
from proctor.runner import execute_run
from proctor.taskload import discover_tasks, find_project_root
from proctor.verify import verify_tasks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="proctor")
    parser.add_argument("--version", action="version", version=f"proctor {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="run one adapter over tasks")
    run_parser.add_argument("--agent", required=True)
    run_parser.add_argument("--tasks", nargs="+", default=["tasks/*"])
    run_parser.add_argument("--output", required=True, type=Path)
    run_parser.add_argument("--repeat", type=int, default=1)
    run_parser.add_argument("--sandbox", choices=["subprocess", "docker"], default="subprocess")
    run_parser.add_argument("--agent-cmd", default=None)
    run_parser.add_argument("--docker-image", default="python:3.12-slim")
    run_parser.add_argument("--memory-mb", type=int, default=1024)
    run_parser.add_argument("--jobs", type=int, default=1)
    run_parser.add_argument("--resume", action="store_true")
    run_parser.add_argument("--label", default=None)

    report_parser = subparsers.add_parser("report", help="write a markdown and html report")
    report_parser.add_argument("runs", nargs="+", type=Path)
    report_parser.add_argument("--output", required=True, type=Path)

    verify_parser = subparsers.add_parser(
        "verify", help="check solutions pass and untouched repos fail"
    )
    verify_parser.add_argument("--tasks", nargs="+", default=["tasks/*"])

    subparsers.add_parser(
        "check-comments", help="fail if source comments or docstrings are present"
    )

    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            return _run(args)
        if args.command == "report":
            return _report(args)
        if args.command == "verify":
            return _verify(args)
        if args.command == "check-comments":
            return _check_comments()
    except (ProctorError, FileExistsError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(f"unknown command {args.command}", file=sys.stderr)
    return 2


def _run(args: argparse.Namespace) -> int:
    if args.repeat < 1:
        raise ProctorError("--repeat must be at least 1")
    if args.memory_mb < 64:
        raise ProctorError("--memory-mb must be at least 64")
    if args.jobs < 1:
        raise ProctorError("--jobs must be at least 1")
    root = find_project_root()
    tasks = discover_tasks(args.tasks, root)
    adapter = build_adapter(args.agent, args.agent_cmd)
    label = args.label or default_label(adapter.name)
    run = execute_run(
        tasks,
        adapter,
        args.output,
        args.repeat,
        args.sandbox,
        args.docker_image,
        args.memory_mb,
        label,
        jobs=args.jobs,
        resume=args.resume,
    )
    print(f"wrote {args.output}")
    if any(
        reason.startswith("harness error:")
        for attempt in run.attempts
        for reason in attempt.reasons
    ):
        return 1
    return 0


def _report(args: argparse.Namespace) -> int:
    runs = [load_run(path) for path in args.runs]
    markdown_path, html_path = write_report(runs, args.output)
    print(f"wrote {markdown_path}")
    print(f"wrote {html_path}")
    return 0


def _verify(args: argparse.Namespace) -> int:
    root = find_project_root()
    tasks = discover_tasks(args.tasks, root)
    problems = verify_tasks(tasks)
    if problems:
        print(f"{len(problems)} problem(s) in {len(tasks)} tasks", file=sys.stderr)
        return 1
    print(f"{len(tasks)} tasks confirmed: solutions pass and untouched repos fail")
    return 0


def _check_comments() -> int:
    root = find_project_root()
    violations = scan_project(root)
    if violations:
        for violation in violations:
            print(violation, file=sys.stderr)
        print(f"{len(violations)} comment violation(s)", file=sys.stderr)
        return 1
    print("no comments or docstrings in scanned sources")
    return 0
