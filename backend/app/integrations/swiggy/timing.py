"""Small, safe timing records for Swiggy work (Task 09A measurements).

Only step names (like "tool:get_restaurant_menu") and milliseconds are recorded: never tokens, ids,
addresses or any response data. Nothing is recorded unless SWIGGY_TIMING_LOGS is True.
"""

import logging
import time
from collections import deque

from app.core.config import settings

logger = logging.getLogger("uvicorn.error")
_recent: deque[tuple[str, float]] = deque(maxlen=1000)


# Records how long one step took, counted from "started" (a time.perf_counter() value). Returns the milliseconds.
def record(step: str, started: float) -> float:
    elapsed_ms = (time.perf_counter() - started) * 1000
    if settings.SWIGGY_TIMING_LOGS:
        _recent.append((step, elapsed_ms))
        logger.info("Swiggy timing: %s %.0f ms", step, elapsed_ms)
    return elapsed_ms


# Records that something happened (for example a cache hit), with no duration.
def note(step: str) -> None:
    if settings.SWIGGY_TIMING_LOGS:
        _recent.append((step, 0.0))
        logger.info("Swiggy timing: %s", step)


# Returns the recorded steps (oldest first) and empties the list. Used by the measurement script and tests.
def take_recent() -> list[tuple[str, float]]:
    steps = list(_recent)
    _recent.clear()
    return steps
