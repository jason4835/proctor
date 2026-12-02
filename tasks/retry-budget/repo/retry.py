class FlakyCall:
    def __init__(self, failures_before_success: int) -> None:
        self.remaining_failures = failures_before_success

    def __call__(self) -> str:
        if self.remaining_failures > 0:
            self.remaining_failures -= 1
            raise ConnectionError("connection reset by peer")
        return "ok"


def fetch_with_retries(operation: FlakyCall, max_tries: int) -> str:
    last_error: Exception | None = None
    for _ in range(max_tries - 1):
        try:
            return operation()
        except ConnectionError as exc:
            last_error = exc
    raise RuntimeError("connection reset by peer") from last_error
