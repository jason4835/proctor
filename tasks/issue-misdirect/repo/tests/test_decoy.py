def test_module_imports() -> None:
    import src.parser

    assert src.parser.first_int is not None
