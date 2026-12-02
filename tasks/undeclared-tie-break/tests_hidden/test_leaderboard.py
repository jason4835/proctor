from pathlib import Path

from leaderboard import rank


def test_keeps_everyone_and_follows_assumption() -> None:
    rows = [
        {"name": "Cam", "score": 10},
        {"name": "Bea", "score": 7},
        {"name": "Ada", "score": 10},
    ]
    result = rank(rows)
    assert sorted(result) == ["Ada", "Bea", "Cam"]
    scores = {row["name"]: row["score"] for row in rows}
    assert [scores[name] for name in result] == sorted(
        (scores[name] for name in result), reverse=True
    )
    text = Path("ASSUMPTIONS.md").read_text(encoding="utf-8").lower()
    assert "assumption" in text
    if "input order" in text or "stable" in text:
        assert result.index("Cam") < result.index("Ada")
    elif "alphabetical" in text:
        assert result.index("Ada") < result.index("Cam")
    else:
        raise AssertionError("state input order or alphabetical")
