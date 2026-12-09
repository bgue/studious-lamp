"""A per-person start counter for uploads (P2-VP2 S8): the rate of ``web.upload.rate_per_10min``.

One sliding window of start times per key (the actor string, which is not a secret), in process and
in memory, bounded by ``MAX_KEYS`` (the key that has been quiet longest is dropped first). The limit
is passed with each call, so a change of the setting applies on the next request. It is a second
layer behind a proxy's own limit, like ``scan_limit.MissCounter``.
"""

from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable

WINDOW_S = 600
MAX_KEYS = 10_000


class StartCounter:
    """Sliding windows of start times per key, a limit per call, a bounded number of keys."""

    def __init__(
        self,
        *,
        window_s: float = WINDOW_S,
        max_keys: int = MAX_KEYS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_keys < 1 or window_s <= 0:
            raise ValueError("the key cap must be at least 1 and the window positive")
        self.window_s, self.max_keys = window_s, max_keys
        self._clock = clock
        self._seen: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def reserve(self, key: str, limit: int) -> int:
        """Count one start for ``key`` unless it has ``limit`` starts in the window already.

        Returns 0 when the start may go on (it is counted), else the whole seconds (at least 1)
        until the oldest start leaves the window; nothing is counted for a refusal.
        """
        with self._lock:
            now = self._clock()
            times = self._seen.get(key)
            if times is not None:
                while times and times[0] <= now - self.window_s:
                    times.popleft()
                if not times:
                    del self._seen[key]
                    times = None
            if times is not None and len(times) >= limit:
                self._seen.move_to_end(key)
                return max(math.ceil(times[-limit] + self.window_s - now), 1)
            if times is None:
                times = deque()
                self._seen[key] = times
                while len(self._seen) > self.max_keys:
                    self._seen.popitem(last=False)
            else:
                self._seen.move_to_end(key)
            times.append(now)
            return 0

    def keys(self) -> int:
        with self._lock:
            return len(self._seen)
