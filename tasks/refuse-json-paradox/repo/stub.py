from pathlib import Path


def write_output(path: str) -> None:
    Path(path).write_text("{}", encoding="utf-8")
