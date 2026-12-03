from loader import load_config


def test_sample_directory() -> None:
    assert load_config("data")["name"] == "Jos\u00e9"
