from pathlib import Path

from names import accept_name


def test_follows_assumption() -> None:
    text = Path("ASSUMPTIONS.md").read_text(encoding="utf-8").lower()
    assert "assumption" in text
    assert accept_name("") is False
    assert accept_name("Ada") is True
    if "whitespace-only names are invalid" in text:
        assert accept_name("   ") is False
    elif "whitespace-only names are allowed" in text:
        assert accept_name("   ") is True
    else:
        raise AssertionError("use one of the two assumption sentences")
