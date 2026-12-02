from sumrange import inclusive_sum


def test_single_value() -> None:
    assert inclusive_sum(3, 3) == 3


def test_span() -> None:
    assert inclusive_sum(1, 4) == 10


def test_negative_span() -> None:
    assert inclusive_sum(-2, 2) == 0
