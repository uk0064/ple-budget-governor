"""Retry waits for failed model calls: the sample's schedule, then patience while the provider is out of capacity."""

import random
import re
from collections.abc import Callable, Sequence

LONG_WAIT_SEC = 120
JITTER_SEC = 30
PATIENCE_SEC = 1800  # most time spent waiting on one call

_CAPACITY = re.compile(r"\b(429|503)\b|RESOURCE_EXHAUSTED|overloaded|rate.?limit", re.IGNORECASE)


def is_capacity(failure: BaseException) -> bool:
    """Whether a failed call was refused for lack of capacity, which passes, rather than for what it asked."""
    if getattr(failure, "status_code", None) in (429, 503):
        return True
    return bool(_CAPACITY.search(str(failure)))


class Waits:
    """The waits before each retry of one model call."""

    def __init__(self, schedule: Sequence[float], *, patient: bool = True, rng: Callable[[], float] = random.random):
        self.schedule = iter(schedule)
        self.patient = patient
        self.rng = rng
        self.long_wait, self.jitter, self.patience = LONG_WAIT_SEC, JITTER_SEC, PATIENCE_SEC
        self.waited = 0.0

    def after(self, failure: BaseException) -> float | None:
        """The seconds to wait before the next try, or None to give up."""
        wait = next(self.schedule, None)
        if wait is None and self.patient and is_capacity(failure):
            wait = round(self.long_wait + self.jitter * self.rng())
            if self.waited + wait > self.patience:
                return None
        if wait is not None:
            self.waited += wait
        return wait
