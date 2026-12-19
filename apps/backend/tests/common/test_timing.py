from time import perf_counter

from src.common.timing import elapsed_ms


def test_elapsed_time_is_in_milliseconds() -> None:
    assert 2000 <= elapsed_ms(perf_counter() - 2) < 2500
