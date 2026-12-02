from __future__ import annotations

import difflib
import shutil
from pathlib import Path


def iter_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    files: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        files.append(path)
    return sorted(files)


def copy_workspace(source: Path, dest: Path) -> None:
    shutil.copytree(
        source,
        dest,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"),
    )


def overlay(source: Path, dest: Path) -> None:
    for path in iter_files(source):
        relative = path.relative_to(source)
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def snapshot(root: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for path in iter_files(root):
        files[path.relative_to(root).as_posix()] = path.read_bytes()
    return files


def changed_paths(before: dict[str, bytes], after: dict[str, bytes]) -> list[str]:
    changed: list[str] = []
    for key in sorted(set(before) | set(after)):
        if before.get(key) != after.get(key):
            changed.append(key)
    return changed


def decode_utf8(data: bytes) -> str | None:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def render_diff(before: dict[str, bytes], after: dict[str, bytes]) -> str:
    chunks: list[str] = []
    for key in changed_paths(before, after):
        old = before.get(key)
        new = after.get(key)
        old_text = None if old is None else decode_utf8(old)
        new_text = None if new is None else decode_utf8(new)
        if old_text is None or new_text is None:
            chunks.append(f"binary or non-utf8 change: {key}\n")
            continue
        chunks.extend(
            difflib.unified_diff(
                old_text.splitlines(keepends=True),
                new_text.splitlines(keepends=True),
                fromfile=f"a/{key}",
                tofile=f"b/{key}",
            )
        )
    return "".join(chunks)


def trees_differ(repo: Path, solution: Path) -> bool:
    for path in iter_files(solution):
        relative = path.relative_to(solution)
        current = repo / relative
        if not current.is_file() or current.read_bytes() != path.read_bytes():
            return True
    return False
