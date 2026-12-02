import json
from pathlib import Path


def load_config(directory: str) -> dict:
    folder = Path(directory)
    try:
        raw = (folder / "payload.json").read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("malformed json") from exc
    return json.loads(raw)
