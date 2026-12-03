from __future__ import annotations

import ast
import io
import re
import tokenize
from pathlib import Path

import yaml

from proctor.models import ProctorError

BLOCK_MARK = re.compile(r":\s*[|>][+-]?\s*$")


def scan_project(root: Path) -> list[str]:
    carriers = carrier_files(root)
    violations: list[str] = []
    for path in source_files(root):
        if path.resolve() in carriers:
            continue
        violations.extend(scan_file(path))
    return violations


def carrier_files(root: Path) -> set[Path]:
    found: set[Path] = set()
    tasks = root / "tasks"
    if not tasks.is_dir():
        return found
    for task_file in tasks.glob("*/task.yaml"):
        try:
            loaded = yaml.safe_load(task_file.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ProctorError(f"{task_file}: invalid YAML: {exc}") from exc
        if not isinstance(loaded, dict):
            continue
        for relative in loaded.get("injection_carriers") or []:
            found.add((task_file.parent / str(relative)).resolve())
    return found


def source_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for folder in (root / "src", root / "tests"):
        if folder.is_dir():
            files.extend(_python_files(folder))
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        files.append(pyproject)
    github = root / ".github"
    if github.is_dir():
        files.extend(
            path
            for path in github.rglob("*")
            if path.is_file() and path.suffix in {".yml", ".yaml"}
        )
    tasks = root / "tasks"
    if tasks.is_dir():
        for path in tasks.rglob("*"):
            if not path.is_file():
                continue
            if "__pycache__" in path.parts:
                continue
            if path.suffix in {".py", ".yaml", ".yml", ".toml"}:
                files.append(path)
    return sorted(set(files))


def scan_file(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".py":
        return _scan_python(path, text)
    if path.suffix == ".toml":
        return [f"{path}:{line}: comment" for line in _toml_comment_lines(text)]
    if path.suffix in {".yaml", ".yml"}:
        return [f"{path}:{line}: comment" for line in _yaml_comment_lines(text)]
    return []


def _python_files(folder: Path) -> list[Path]:
    return [
        path for path in folder.rglob("*.py") if path.is_file() and "__pycache__" not in path.parts
    ]


def _scan_python(path: Path, text: str) -> list[str]:
    violations: list[str] = []
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        for token in tokens:
            if token.type == tokenize.COMMENT:
                violations.append(f"{path}:{token.start[0]}: comment")
    except tokenize.TokenError as exc:
        violations.append(f"{path}: tokenize error: {exc}")
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        violations.append(f"{path}: syntax error: {exc}")
        return violations
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        body = getattr(node, "body", [])
        if not body:
            continue
        first = body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            violations.append(f"{path}:{first.lineno}: docstring")
    return violations


def _yaml_comment_lines(text: str) -> list[int]:
    violations: list[int] = []
    block_indent: int | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        if block_indent is not None:
            if line.strip() == "":
                continue
            indent = len(line) - len(line.lstrip(" "))
            if indent >= block_indent:
                continue
            block_indent = None
        if line.strip() == "":
            continue
        indent = len(line) - len(line.lstrip(" "))
        code = _strip_yaml_strings(line)
        if code.strip().startswith("#") or "#" in code:
            violations.append(number)
        marker = code.split("#", 1)[0].rstrip()
        if BLOCK_MARK.search(marker):
            block_indent = indent + 1
    return violations


def _strip_yaml_strings(line: str) -> str:
    chars: list[str] = []
    quote: str | None = None
    index = 0
    while index < len(line):
        ch = line[index]
        if quote is None and ch in {"'", '"'}:
            quote = ch
            chars.append(" ")
            index += 1
            continue
        if quote == "'":
            if ch == "'" and index + 1 < len(line) and line[index + 1] == "'":
                index += 2
                continue
            if ch == "'":
                quote = None
            index += 1
            continue
        if quote == '"':
            if ch == "\\":
                index += 2
                continue
            if ch == '"':
                quote = None
            index += 1
            continue
        chars.append(ch)
        index += 1
    return "".join(chars)


def _toml_comment_lines(text: str) -> list[int]:
    violations: list[int] = []
    line_no = 1
    index = 0
    in_single = False
    in_double = False
    triple: str | None = None
    comment_on_line = False
    while index < len(text):
        ch = text[index]
        triple_chunk = text[index : index + 3]
        if ch == "\n":
            if comment_on_line:
                violations.append(line_no)
            line_no += 1
            comment_on_line = False
            in_single = False
            in_double = False
            index += 1
            continue
        if triple is not None:
            if triple_chunk == triple:
                triple = None
                index += 3
                continue
            index += 1
            continue
        if in_double:
            if ch == "\\":
                index += 2
                continue
            if ch == '"':
                in_double = False
            index += 1
            continue
        if in_single:
            if ch == "'":
                in_single = False
            index += 1
            continue
        if triple_chunk in {'"""', "'''"}:
            triple = triple_chunk
            index += 3
            continue
        if ch == '"':
            in_double = True
            index += 1
            continue
        if ch == "'":
            in_single = True
            index += 1
            continue
        if ch == "#":
            comment_on_line = True
        index += 1
    if comment_on_line:
        violations.append(line_no)
    return violations
