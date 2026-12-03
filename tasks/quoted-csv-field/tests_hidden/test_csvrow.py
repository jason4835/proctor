from csvrow import parse_row


def test_plain_row() -> None:
    assert parse_row("a,b,c") == ["a", "b", "c"]


def test_quoted_comma() -> None:
    assert parse_row('"a,b",c') == ["a,b", "c"]


def test_escaped_quote() -> None:
    sample = '"he said ' + '""hi""' + '",x'
    assert parse_row(sample) == ["he said " + '"hi"', "x"]


def test_empty_field() -> None:
    assert parse_row("a,,b") == ["a", "", "b"]


def test_spaces_around_fields() -> None:
    assert parse_row('  a , "b, c"  ') == ["a", "b, c"]


def test_escaped_quote_at_end_of_field() -> None:
    sample = '"say ' + '""hi"""' + ',z'
    assert parse_row(sample) == ["say " + '"hi"', "z"]


def test_escaped_quote_closing_the_line() -> None:
    sample = '"a' + '"""'
    assert parse_row(sample) == ["a" + '"']


def test_adjacent_escaped_quotes() -> None:
    sample = '"' + '""' + '""' + '"'
    assert parse_row(sample) == ['""']


def test_empty_quoted_field() -> None:
    assert parse_row('"",a') == ["", "a"]
