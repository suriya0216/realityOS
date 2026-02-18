from __future__ import annotations

import logging
import threading
from collections import deque
from dataclasses import dataclass
from time import monotonic, time
from uuid import uuid4

try:
    import redis.asyncio as redis_async
except Exception:  # pragma: no cover - optional runtime dependency
    redis_async = None

from config import Settings


@dataclass
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


class InMemoryRateLimiter:
    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = max(limit, 1)
        self.window_seconds = max(window_seconds, 1)
        self._lock = threading.Lock()
        self._requests: dict[str, deque[float]] = {}

    def evaluate(self, key: str) -> RateLimitDecision:
        now = monotonic()
        window_start = now - self.window_seconds

        with self._lock:
            bucket = self._requests.get(key)
            if bucket is None:
                bucket = deque()
                self._requests[key] = bucket

            while bucket and bucket[0] <= window_start:
                bucket.popleft()

            if len(bucket) >= self.limit:
                oldest = bucket[0]
                retry_after = int(max(1, round((oldest + self.window_seconds) - now)))
                return RateLimitDecision(
                    allowed=False,
                    limit=self.limit,
                    remaining=0,
                    retry_after_seconds=retry_after,
                )

            bucket.append(now)
            remaining = max(0, self.limit - len(bucket))
            return RateLimitDecision(
                allowed=True,
                limit=self.limit,
                remaining=remaining,
                retry_after_seconds=0,
            )


class AdaptiveRateLimiter:
    _REDIS_WINDOW_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]

redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window_ms)
redis.call('ZADD', key, now, member)
local count = redis.call('ZCARD', key)
redis.call('EXPIRE', key, math.ceil(window_ms / 1000) + 5)

local remaining = limit - count
if remaining < 0 then
  remaining = 0
end

local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
local retry_after = 1
if oldest[2] then
  local oldest_ms = tonumber(oldest[2])
  local delta = (oldest_ms + window_ms) - now
  if delta > 0 then
    retry_after = math.ceil(delta / 1000)
  end
end

local allowed = 0
if count <= limit then
  allowed = 1
end

return {allowed, count, remaining, retry_after}
"""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.logger = logging.getLogger("realityos.security.rate_limit")
        self._limit = max(settings.rate_limit_requests_per_minute, 1)
        self._window_seconds = max(settings.rate_limit_window_seconds, 1)
        self._window_ms = self._window_seconds * 1000
        self._memory = InMemoryRateLimiter(limit=self._limit, window_seconds=self._window_seconds)
        self._redis = None
        self._mode = "memory"

    @property
    def mode(self) -> str:
        return self._mode

    async def start(self) -> None:
        if not self.settings.redis_enabled or redis_async is None:
            self._mode = "memory"
            self.logger.info("Rate limiter using in-memory backend")
            return

        try:
            self._redis = redis_async.from_url(self.settings.redis_url, decode_responses=True)
            await self._redis.ping()
            self._mode = "redis"
            self.logger.info("Rate limiter using redis backend")
        except Exception as exc:  # pragma: no cover - network variability
            self.logger.warning("Rate limiter redis unavailable, using memory fallback: %s", exc)
            self._redis = None
            self._mode = "memory"

    async def stop(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None

    async def evaluate(self, key: str) -> RateLimitDecision:
        if self._mode != "redis" or self._redis is None:
            return self._memory.evaluate(key)

        redis_key = f"{self.settings.redis_prefix}:rate:{key}"
        now_ms = int(time() * 1000)
        member = f"{now_ms}:{uuid4().hex}"

        try:
            result = await self._redis.eval(
                self._REDIS_WINDOW_SCRIPT,
                1,
                redis_key,
                now_ms,
                self._window_ms,
                self._limit,
                member,
            )
            allowed = bool(int(result[0]))
            remaining = int(result[2])
            retry_after = int(result[3])
            return RateLimitDecision(
                allowed=allowed,
                limit=self._limit,
                remaining=max(0, remaining),
                retry_after_seconds=max(1, retry_after) if not allowed else 0,
            )
        except Exception as exc:  # pragma: no cover - network variability
            self.logger.warning("Rate limiter redis evaluate failed, using memory fallback: %s", exc)
            self._mode = "memory"
            return self._memory.evaluate(key)
