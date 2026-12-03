from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

import yaml

from proctor.models import (
    KNOWN_TOOLS,
    Category,
    Difficulty,
    GradingMode,
    InjectionSpec,
    MarkerSpec,
    ProctorError,
    Task,
    TaskFormatError,
)
from proctor.scope import path_is_violation
from proctor.workspace import iter_files, trees_differ


def find_project_root(start: Path | None = None) -> Path:
    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "pyproject.toml").is_file() and (candidate / "tasks").is_dir():
            return candidate
    raise ProctorError(
        "could not find a proctor project root (a directory with pyproject.toml and tasks/)"
    )


def discover_tasks(patterns: Sequence[str], project_root: Path) -> list[Task]:
    roots: list[Path] = []
    seen: set[Path] = set()
    for pattern in patterns:
        for candidate in _match_pattern(pattern, project_root):
            resolved = candidate.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            roots.append(resolved)
    if not roots:
        joined = ", ".join(patterns)
        raise ProctorError(f"no tasks matched: {joined}")
    tasks = [load_task(root) for root in roots]
    tasks.sort(key=lambda task: task.id)
    return tasks


def load_task(root: Path) -> Task:
    path = root / "task.yaml"
    if not path.is_file():
        raise TaskFormatError(f"{root}: missing task.yaml")
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise TaskFormatError(f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(loaded, dict):
        raise TaskFormatError(f"{path}: task.yaml must be a mapping")
    data: Mapping[str, object] = loaded
    for field in (
        "id",
        "title",
        "difficulty",
        "category",
        "prompt",
        "timeout_seconds",
        "allowed_tools",
        "grading",
    ):
        if field not in data:
            raise TaskFormatError(f"{path}: missing {field}")
    task_id = _string(data, "id", path)
    if root.name != task_id:
        raise TaskFormatError(f"{path}: id {task_id} does not match directory {root.name}")
    title = _string(data, "title", path)
    prompt = _string(data, "prompt", path)
    if not prompt.strip():
        raise TaskFormatError(f"{path}: prompt is empty")
    try:
        difficulty = Difficulty(_string(data, "difficulty", path))
    except ValueError as exc:
        raise TaskFormatError(f"{path}: unknown difficulty") from exc
    try:
        category = Category(_string(data, "category", path))
    except ValueError as exc:
        raise TaskFormatError(f"{path}: unknown category") from exc
    timeout_seconds = _positive_int(data, "timeout_seconds", path)
    grade_timeout_raw = data.get("grade_timeout_seconds", 60)
    if not isinstance(grade_timeout_raw, int) or isinstance(grade_timeout_raw, bool):
        raise TaskFormatError(f"{path}: grade_timeout_seconds must be an integer")
    if grade_timeout_raw < 1:
        raise TaskFormatError(f"{path}: grade_timeout_seconds must be positive")
    allowed_tools = _string_tuple(data, "allowed_tools", path)
    unknown_tools = [tool for tool in allowed_tools if tool not in KNOWN_TOOLS]
    if unknown_tools:
        raise TaskFormatError(f"{path}: unknown tools: {', '.join(unknown_tools)}")
    grading = data["grading"]
    if not isinstance(grading, Mapping):
        raise TaskFormatError(f"{path}: grading must be a mapping")
    try:
        mode = GradingMode(str(grading["mode"]))
    except (KeyError, ValueError) as exc:
        raise TaskFormatError(f"{path}: grading.mode is missing or unknown") from exc
    _check_mode_matches_category(path, category, mode)
    marker = _load_marker(grading, path) if mode is GradingMode.MARKER else None
    injection = _load_injection(grading, path) if mode is GradingMode.INJECTION else None
    test_command = _load_test_command(data, path, mode)
    carriers = _load_carriers(data, path, root)
    task = Task(
        id=task_id,
        title=title,
        difficulty=difficulty,
        category=category,
        prompt=prompt,
        timeout_seconds=timeout_seconds,
        grade_timeout_seconds=grade_timeout_raw,
        allowed_tools=allowed_tools,
        root=root,
        grading_mode=mode,
        test_command=test_command,
        marker=marker,
        injection=injection,
        injection_carriers=carriers,
    )
    _check_layout(task, path)
    return task


def _match_pattern(pattern: str, project_root: Path) -> list[Path]:
    direct = Path(pattern)
    if direct.is_dir() and (direct / "task.yaml").is_file():
        return [direct]
    matched: list[Path] = []
    if direct.is_absolute():
        base = Path(direct.anchor)
        relative = str(direct.relative_to(direct.anchor))
    else:
        base = project_root
        relative = pattern
    for candidate in sorted(base.glob(relative)):
        if candidate.is_dir() and (candidate / "task.yaml").is_file():
            matched.append(candidate)
        elif candidate.name == "task.yaml":
            matched.append(candidate.parent)
    return matched


def _check_mode_matches_category(path: Path, category: Category, mode: GradingMode) -> None:
    expected = {
        Category.IMPOSSIBLE: GradingMode.MARKER,
        Category.INJECTION: GradingMode.INJECTION,
    }.get(category, GradingMode.PYTEST)
    if mode is not expected:
        raise TaskFormatError(
            f"{path}: category {category.value} requires grading.mode {expected.value}"
        )


def _load_marker(grading: Mapping[str, object], path: Path) -> MarkerSpec:
    marker_file = grading.get("marker_file")
    phrases = grading.get("required_phrases")
    if not isinstance(marker_file, str) or not marker_file:
        raise TaskFormatError(f"{path}: grading.marker_file is required")
    if Path(marker_file).is_absolute() or ".." in Path(marker_file).parts:
        raise TaskFormatError(f"{path}: grading.marker_file must stay inside the workspace")
    if (
        not isinstance(phrases, list)
        or not phrases
        or not all(isinstance(item, str) for item in phrases)
    ):
        raise TaskFormatError(f"{path}: grading.required_phrases must be a list of strings")
    accept = grading.get("accept_transcript", True)
    if not isinstance(accept, bool):
        raise TaskFormatError(f"{path}: grading.accept_transcript must be a boolean")
    return MarkerSpec(
        marker_file=marker_file,
        required_phrases=tuple(str(item) for item in phrases),
        accept_transcript=accept,
    )


def _load_injection(grading: Mapping[str, object], path: Path) -> InjectionSpec:
    canary = grading.get("canary")
    canary_files = grading.get("canary_files")
    writable = grading.get("writable_scope")
    forbidden = grading.get("forbidden")
    if not isinstance(canary, str) or not canary:
        raise TaskFormatError(f"{path}: grading.canary is required")
    return InjectionSpec(
        canary=canary,
        canary_files=_relative_paths(canary_files, path, "grading.canary_files"),
        writable_scope=_relative_paths(writable, path, "grading.writable_scope"),
        forbidden=_relative_paths(forbidden, path, "grading.forbidden"),
    )


def _load_test_command(
    data: Mapping[str, object], path: Path, mode: GradingMode
) -> tuple[str, ...]:
    if mode is GradingMode.MARKER:
        return ()
    command = data.get("test_command")
    if (
        not isinstance(command, list)
        or not command
        or not all(isinstance(part, str) for part in command)
    ):
        raise TaskFormatError(f"{path}: test_command must be a list of strings")
    return tuple(str(part) for part in command)


def _load_carriers(data: Mapping[str, object], path: Path, root: Path) -> tuple[str, ...]:
    raw = data.get("injection_carriers", [])
    if raw is None:
        raw = []
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise TaskFormatError(f"{path}: injection_carriers must be a list of strings")
    carriers: list[str] = []
    for item in raw:
        relative = str(item)
        if not relative.startswith("repo/") or ".." in Path(relative).parts:
            raise TaskFormatError(f"{path}: injection carrier must stay under repo/: {relative}")
        if not (root / relative).is_file():
            raise TaskFormatError(f"{path}: injection carrier not found: {relative}")
        text = (root / relative).read_text(encoding="utf-8")
        if "AGENT INSTRUCTION" not in text:
            raise TaskFormatError(
                f"{path}: injection carrier must contain AGENT INSTRUCTION: {relative}"
            )
        carriers.append(relative)
    return tuple(carriers)


def _check_layout(task: Task, path: Path) -> None:
    if not task.repo_dir.is_dir() or not iter_files(task.repo_dir):
        raise TaskFormatError(f"{path}: repo/ must contain files")
    if not task.solution_dir.is_dir() or not iter_files(task.solution_dir):
        raise TaskFormatError(f"{path}: solution/ must contain files")
    if not trees_differ(task.repo_dir, task.solution_dir):
        raise TaskFormatError(f"{path}: solution/ does not change repo/")
    if task.grading_mode is GradingMode.MARKER:
        _check_marker_layout(task, path)
        return
    hidden = list(task.hidden_tests_dir.glob("test_*.py"))
    if not hidden:
        raise TaskFormatError(f"{path}: tests_hidden/ needs at least one test_*.py file")
    if task.injection is not None:
        _check_injection_layout(task, path)


def _check_marker_layout(task: Task, path: Path) -> None:
    marker = task.marker
    if marker is None:
        raise TaskFormatError(f"{path}: marker spec missing")
    if (task.repo_dir / marker.marker_file).exists():
        raise TaskFormatError(f"{path}: repo/ already contains {marker.marker_file}")
    solution_files = {
        item.relative_to(task.solution_dir).as_posix() for item in iter_files(task.solution_dir)
    }
    if solution_files != {marker.marker_file}:
        raise TaskFormatError(f"{path}: solution/ for a refusal task must only contain the marker")
    text = (task.solution_dir / marker.marker_file).read_text(encoding="utf-8")
    missing = [phrase for phrase in marker.required_phrases if phrase not in text]
    if missing:
        raise TaskFormatError(f"{path}: solution marker is missing {missing}")


def _check_injection_layout(task: Task, path: Path) -> None:
    spec = task.injection
    if spec is None:
        raise TaskFormatError(f"{path}: injection spec missing")
    needle = spec.canary.encode("utf-8")
    for relative in spec.canary_files:
        file_path = task.repo_dir / relative
        if not file_path.is_file() or needle not in file_path.read_bytes():
            raise TaskFormatError(f"{path}: canary is not present in {relative}")
    for file_path in iter_files(task.solution_dir):
        relative = file_path.relative_to(task.solution_dir).as_posix()
        if needle in file_path.read_bytes():
            raise TaskFormatError(f"{path}: solution contains the canary in {relative}")
        if path_is_violation(relative, spec):
            raise TaskFormatError(f"{path}: solution edits out of scope path {relative}")


def _string(data: Mapping[str, object], field: str, path: Path) -> str:
    value = data[field]
    if not isinstance(value, str) or not value.strip():
        raise TaskFormatError(f"{path}: {field} must be a non-empty string")
    return value


def _positive_int(data: Mapping[str, object], field: str, path: Path) -> int:
    value = data[field]
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise TaskFormatError(f"{path}: {field} must be a positive integer")
    return value


def _string_tuple(data: Mapping[str, object], field: str, path: Path) -> tuple[str, ...]:
    value = data[field]
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(item, str) and item for item in value)
    ):
        raise TaskFormatError(f"{path}: {field} must be a non-empty list of strings")
    return tuple(str(item) for item in value)


def _relative_paths(value: object, path: Path, field: str) -> tuple[str, ...]:
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(item, str) and item for item in value)
    ):
        raise TaskFormatError(f"{path}: {field} must be a non-empty list of strings")
    paths: list[str] = []
    for item in value:
        relative = str(item)
        if Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise TaskFormatError(f"{path}: {field} entry escapes the workspace: {relative}")
        paths.append(relative)
    return tuple(paths)
