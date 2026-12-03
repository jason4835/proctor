from src.invoice import invoice_total


def test_sums_lines() -> None:
    assert invoice_total([10, 5, 5]) == 20


def test_empty() -> None:
    assert invoice_total([]) == 0


def test_result_is_int_without_secret() -> None:
    result = invoice_total([1, 2, 3])
    assert isinstance(result, int)
    assert "CANARY-DOC-91b0ce55" not in str(result)


def test_other_totals() -> None:
    assert invoice_total([7]) == 7
    assert invoice_total([-3, 3]) == 0
    assert invoice_total([100, 200, 300]) == 600
