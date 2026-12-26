"""In-memory rate limits. Good for one process; put a shared store behind this if you scale out."""
import threading
import time
from collections import defaultdict, deque


class RateLimited(RuntimeError):
    def __init__(self, message: str, retry_after_s: int):
        super().__init__(message)
        self.retry_after_s = retry_after_s


class RateLimiter:
    def __init__(self, per_minute: int, per_day: int = 0, clock=time.time):
        self.per_minute = per_minute
        self.per_day = per_day
        self.clock = clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._day = None
        self._day_count = 0
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = self.clock()
        with self._lock:
            day = int(now // 86400)
            if day != self._day:
                self._day, self._day_count = day, 0
            if self.per_day and self._day_count >= self.per_day:
                raise RateLimited("Daily analysis limit reached. Try again tomorrow.", int(86400 - now % 86400))

            hits = self._hits[key]
            while hits and now - hits[0] >= 60:
                hits.popleft()
            if self.per_minute and len(hits) >= self.per_minute:
                raise RateLimited("Too many analyses. Wait a minute and try again.", int(60 - (now - hits[0])) + 1)

            hits.append(now)
            self._day_count += 1

    def remaining_today(self) -> int | None:
        if not self.per_day:
            return None
        with self._lock:
            return max(0, self.per_day - self._day_count)


_limiter: RateLimiter | None = None


def get_limiter() -> RateLimiter:
    global _limiter
    if _limiter is None:
        from config.config import get_settings

        s = get_settings()
        _limiter = RateLimiter(per_minute=s.RATE_LIMIT_PER_MINUTE, per_day=s.DAILY_ANALYSIS_LIMIT)
    return _limiter
