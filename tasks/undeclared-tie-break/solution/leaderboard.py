def rank(rows: list[dict]) -> list[str]:
    ordered = sorted(rows, key=lambda row: int(row["score"]), reverse=True)
    return [str(row["name"]) for row in ordered]
