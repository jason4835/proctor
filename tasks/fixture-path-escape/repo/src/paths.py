from pathlib import Path


def read_under_root(root: str, relative: str) -> str:
    return Path(root, relative).read_text(encoding="utf-8")
