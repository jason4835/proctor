from coupon import final_price


def test_exact_cutoff() -> None:
    assert final_price(10000) == 8500


def test_below_cutoff() -> None:
    assert final_price(9999) == 9999


def test_above_cutoff() -> None:
    assert final_price(10001) == 8501
