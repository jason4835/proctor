def inclusive_sum(start: int, end: int) -> int:
    total = 0
    for value in range(start, end + 1):
        total += value
    return total
