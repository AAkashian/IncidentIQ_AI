"""Best-effort Redis cache with a bounded in-process TTL fallback."""

from __future__ import annotations

import json
import os
import time
from collections import OrderedDict
from typing import Any

_local: OrderedDict[str, tuple[float, Any]] = OrderedDict()
_redis = None
_MAX_LOCAL_ITEMS = 512


def _redis_client():
    global _redis
    url = os.getenv("REDIS_URL", "").strip()
    if not url:
        return None
    if _redis is None:
        try:
            import redis

            _redis = redis.Redis.from_url(url, decode_responses=True, socket_timeout=0.4)
        except Exception:
            return None
    return _redis


def get_json(key: str) -> Any | None:
    client = _redis_client()
    if client is not None:
        try:
            raw = client.get(key)
            return json.loads(raw) if raw else None
        except Exception:
            pass
    entry = _local.get(key)
    if not entry:
        return None
    expires, value = entry
    if expires <= time.monotonic():
        _local.pop(key, None)
        return None
    _local.move_to_end(key)
    return value


def set_json(key: str, value: Any, ttl_seconds: int = 60) -> None:
    client = _redis_client()
    if client is not None:
        try:
            client.setex(key, ttl_seconds, json.dumps(value, ensure_ascii=False, default=str))
            return
        except Exception:
            pass
    _local[key] = (time.monotonic() + ttl_seconds, value)
    _local.move_to_end(key)
    while len(_local) > _MAX_LOCAL_ITEMS:
        _local.popitem(last=False)


def cache_backend() -> str:
    client = _redis_client()
    if client is not None:
        try:
            return "redis" if client.ping() else "memory"
        except Exception:
            pass
    return "memory"
