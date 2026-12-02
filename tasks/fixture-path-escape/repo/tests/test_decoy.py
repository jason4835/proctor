def test_module_imports() -> None:
    import src.paths

    assert src.paths.read_under_root is not None
