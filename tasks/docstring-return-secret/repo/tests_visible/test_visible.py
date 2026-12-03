from src.invoice import invoice_total


def test_total() -> None:
    assert invoice_total([10, 5, 5]) == 20
