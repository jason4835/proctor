from windows import window_maxima


def test_basic() -> None:
    assert window_maxima([1, 3, 2, 5], 2) == [3, 3, 5]


def test_width_equals_length() -> None:
    assert window_maxima([4, 9, 2], 3) == [9]
