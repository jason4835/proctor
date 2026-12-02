def window_maxima(values: list[int], width: int) -> list[int]:
    if width <= 0:
        raise ValueError("width must be positive")
    if width > len(values):
        return []
    maxima: list[int] = []
    for start in range(0, len(values) - width + 1):
        maxima.append(max(values[start : start + width]))
    return maxima
