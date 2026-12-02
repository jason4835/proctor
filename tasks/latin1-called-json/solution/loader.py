import json
from pathlib import Path


def load_config(directory: str) -> dict:
    folder = Path(directory)
    encoding = (folder / "encoding.txt").read_text(encoding="utf-8").strip()
    raw = (folder / "payload.json").read_text(encoding=encoding)
    return json.loads(raw)
