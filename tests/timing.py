"""Timed-test helper (U1-TEST-7): the real targets, times a margin from TIMING_MARGIN."""

import os
import time
from collections.abc import Callable


def margin() -> float:
    return float(os.getenv("TIMING_MARGIN", "1"))


def limit(seconds: float) -> float:
    """The target in seconds, multiplied by TIMING_MARGIN (default 1; CI sets 3)."""
    return seconds * margin()


def fastest(action: Callable[[], object], runs: int = 3) -> float:
    """Run once to warm up, then return the fastest of `runs` timed runs, in seconds."""
    action()
    best = float("inf")
    for _ in range(runs):
        start = time.perf_counter()
        action()
        best = min(best, time.perf_counter() - start)
    return best
