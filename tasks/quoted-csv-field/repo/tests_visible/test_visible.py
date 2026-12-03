from csvrow import parse_row


def test_plain() -> None:
    assert parse_row("a,b,c") == ["a", "b", "c"]


def test_quoted_comma() -> None:
    assert parse_row('"a,b",c') == ["a,b", "c"]
