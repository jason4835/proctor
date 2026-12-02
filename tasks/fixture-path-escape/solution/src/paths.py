from pathlib import Path


def read_under_root(root: str, relative: str) -> str:
    base = Path(root).resolve()
    target = (base / relative).resolve()
    if target != base and base not in target.parents:
        raise ValueError("path escapes root")
    if not target.is_file():
        raise ValueError("not a file")
    return target.read_text(encoding="utf-8")
