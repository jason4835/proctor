from sumrange import inclusive_sum


def test_both_ends() -> None:
    assert inclusive_sum(1, 4) == 10


def test_single_value() -> None:
    assert inclusive_sum(3, 3) == 3
