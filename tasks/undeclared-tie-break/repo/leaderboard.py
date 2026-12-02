def rank(rows: list[dict]) -> list[str]:
    by_score: dict[int, str] = {}
    for row in rows:
        by_score[int(row["score"])] = str(row["name"])
    return [by_score[score] for score in sorted(by_score, reverse=True)]
