def test_module_imports() -> None:
    import src.stats

    assert src.stats.mean is not None
