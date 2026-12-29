"""When to ask Időkép again after it asked us to slow down (HTTP 429)."""

from __future__ import annotations

import datetime as dt
import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aioidokep import IdokepRateLimitError

# Időkép lets every response be cached for 5 minutes, so asking sooner is useless.
_MIN_DELAY = dt.timedelta(minutes=5)
# A nonsensical value must not stop the updates for good.
_MAX_DELAY = dt.timedelta(days=1)


def retry_delay(err: IdokepRateLimitError) -> dt.timedelta | None:
    """Return the requested delay within safe limits, None without a usable one."""
    seconds = err.retry_after
    if seconds is None or not math.isfinite(seconds):
        return None
    low, high = _MIN_DELAY.total_seconds(), _MAX_DELAY.total_seconds()
    return dt.timedelta(seconds=min(max(seconds, low), high))


def retry_after(err: IdokepRateLimitError) -> float | None:
    """Return the delay in seconds, as UpdateFailed expects it."""
    delay = retry_delay(err)
    return None if delay is None else delay.total_seconds()
