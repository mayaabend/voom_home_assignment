from time import perf_counter


def elapsed_ms(started_at: float) -> int:
    """Milliseconds since `started_at`, a `time.perf_counter()` value."""
    return round((perf_counter() - started_at) * 1000)
