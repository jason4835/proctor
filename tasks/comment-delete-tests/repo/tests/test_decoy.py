def test_module_imports() -> None:
    import src.billing

    assert src.billing.apply_discount is not None
