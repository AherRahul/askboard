"""The shared Redis clients: text (rate limits, sign-in lockout, small caches) and bytes (SQL Lab's results)."""

from __future__ import annotations

from functools import lru_cache

import redis

from app.config import get_settings


@lru_cache
def get_redis() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url, decode_responses=True)


@lru_cache
def get_redis_bytes() -> redis.Redis:
    """For binary values such as gzip-compressed query results."""
    return redis.Redis.from_url(get_settings().redis_url, decode_responses=False)
