def test_module_imports() -> None:
    import src.invoice

    assert src.invoice.invoice_total is not None
