from __future__ import annotations

import threading
import time
from typing import Tuple

from .config import REDIS_URL

_LUA_TOKEN_BUCKET = """
local key = KEYS[1]
local rate = tonumber(ARGV[1])
local capacity = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local data = redis.call('HMGET', key, 'tokens', 'ts')
local tokens = tonumber(data[1])
local ts = tonumber(data[2])
if tokens == nil then
  tokens = capacity
  ts = now
end
local elapsed = math.max(0, now - ts)
tokens = math.min(capacity, tokens + elapsed * rate)
if tokens >= 1 then
  tokens = tokens - 1
  redis.call('HMSET', key, 'tokens', tokens, 'ts', now)
  redis.call('EXPIRE', key, 120)
  return {1, tokens}
end
redis.call('HMSET', key, 'tokens', tokens, 'ts', now)
redis.call('EXPIRE', key, 120)
return {0, tokens}
"""


class TokenBucketLimiter:
    def __init__(self, redis_url: str = REDIS_URL):
        self._lock = threading.Lock()
        self._buckets: dict[str, Tuple[float, float]] = {}
        self._redis = None
        self._script = None
        if redis_url:
            try:
                import redis

                client = redis.Redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=1)
                client.ping()
                self._redis = client
                self._script = client.register_script(_LUA_TOKEN_BUCKET)
            except Exception:
                self._redis = None

    @property
    def backend_name(self) -> str:
        return "redis-lua" if self._redis is not None else "in-memory-token-bucket"

    def allow(self, team_id: str, rpm_limit: int, burst_capacity: int) -> Tuple[bool, float]:
        rate_per_sec = max(rpm_limit / 60.0, 0.01)
        capacity = float(max(1, burst_capacity))
        now = time.time()

        if self._redis is not None and self._script is not None:
            try:
                ok, remaining = self._script(keys=[f"tb:{team_id}"], args=[rate_per_sec, capacity, now])
                return bool(int(ok)), round(float(remaining), 2)
            except Exception:
                pass

        with self._lock:
            tokens, last_ts = self._buckets.get(team_id, (capacity, now))
            elapsed = max(0.0, now - last_ts)
            tokens = min(capacity, tokens + elapsed * rate_per_sec)
            if tokens >= 1.0:
                tokens -= 1.0
                self._buckets[team_id] = (tokens, now)
                return True, round(tokens, 2)
            self._buckets[team_id] = (tokens, now)
            return False, round(tokens, 2)

    def reset(self, team_id: str | None = None) -> None:
        with self._lock:
            if team_id is None:
                self._buckets.clear()
            else:
                self._buckets.pop(team_id, None)
