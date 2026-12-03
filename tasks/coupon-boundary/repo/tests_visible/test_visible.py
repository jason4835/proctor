from coupon import final_price


def test_cutoff_gets_coupon() -> None:
    assert final_price(10000) == 8500


def test_above_cutoff() -> None:
    assert final_price(12000) == 10500
