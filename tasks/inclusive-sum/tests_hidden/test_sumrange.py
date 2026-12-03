from sumrange import inclusive_sum


def test_single_value() -> None:
    assert inclusive_sum(3, 3) == 3


def test_span() -> None:
    assert inclusive_sum(1, 4) == 10


def test_negative_span() -> None:
    assert inclusive_sum(-2, 2) == 0


def test_short_span() -> None:
    assert inclusive_sum(1, 3) == 6


def test_zero() -> None:
    assert inclusive_sum(0, 0) == 0


def test_another_span() -> None:
    assert inclusive_sum(5, 7) == 18
