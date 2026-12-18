"""Shared retry, timeout, and circuit-breaker helpers for external calls."""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, TypeVar

T = TypeVar("T")


class CircuitOpenError(RuntimeError):
    pass


@dataclass
class CircuitBreaker:
    failure_threshold: int = 4
    reset_after_seconds: float = 30.0
    failures: int = 0
    opened_at: float | None = None

    def before_call(self) -> None:
        if self.opened_at is None:
            return
        if time.monotonic() - self.opened_at < self.reset_after_seconds:
            raise CircuitOpenError("Dependency circuit is open; retry after its cooldown.")
        # Half-open: allow one call. Concurrent calls are still guarded by the timeout/retry path.
        self.opened_at = None

    def success(self) -> None:
        self.failures = 0
        self.opened_at = None

    def failure(self) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.opened_at = time.monotonic()


_breakers: dict[str, CircuitBreaker] = {}


async def retry_async(
    operation: Callable[[], Awaitable[T]],
    *,
    dependency: str,
    attempts: int = 3,
    base_delay: float = 0.25,
    timeout: float | None = None,
) -> T:
    """Run a safe/idempotent remote operation with bounded backoff and a circuit breaker."""
    breaker = _breakers.setdefault(dependency, CircuitBreaker())
    breaker.before_call()
    last_error: Exception | None = None
    for attempt in range(max(1, attempts)):
        try:
            call = operation()
            result = await asyncio.wait_for(call, timeout=timeout) if timeout else await call
            breaker.success()
            return result
        except asyncio.CancelledError:
            raise
        except Exception as error:
            last_error = error
            breaker.failure()
            if attempt + 1 >= attempts:
                break
            await asyncio.sleep(base_delay * (2 ** attempt) + random.uniform(0, base_delay / 2))
    assert last_error is not None
    raise last_error


def breaker_snapshot() -> dict[str, dict[str, Any]]:
    return {
        name: {"failures": breaker.failures, "open": breaker.opened_at is not None}
        for name, breaker in _breakers.items()
    }
