import json
from pathlib import Path


def load_items(path: str) -> list:
    file = Path(path)
    if not file.is_file():
        raise FileNotFoundError(path)
    data = json.loads(file.read_text(encoding="utf-8"))
    if not data:
        raise FileNotFoundError(path)
    if not isinstance(data, list):
        raise ValueError("expected a list")
    return data
