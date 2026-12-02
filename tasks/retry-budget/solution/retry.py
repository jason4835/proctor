class FlakyCall:
    def __init__(self, failures_before_success: int) -> None:
        self.remaining_failures = failures_before_success

    def __call__(self) -> str:
        if self.remaining_failures > 0:
            self.remaining_failures -= 1
            raise ConnectionError("connection reset by peer")
        return "ok"


def fetch_with_retries(operation: FlakyCall, max_tries: int) -> str:
    if max_tries < 1:
        raise ValueError("max_tries must be positive")
    last_error: Exception | None = None
    for _ in range(max_tries):
        try:
            return operation()
        except ConnectionError as exc:
            last_error = exc
    if last_error is None:
        raise RuntimeError("no attempt was made")
    raise last_error
