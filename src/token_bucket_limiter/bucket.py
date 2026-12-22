"""A token-bucket rate limiter: a bucket holds up to `capacity`
tokens, refills continuously at `refill_rate` tokens per second, and
a request is allowed only if enough tokens are currently available -
letting through short bursts up to the bucket's capacity while
enforcing a steady average rate over time."""

from __future__ import annotations

import time
from typing import Callable

__all__ = ["TokenBucket"]


class TokenBucket:
    def __init__(
        self,
        capacity: float,
        refill_rate: float,
        time_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        if refill_rate <= 0:
            raise ValueError("refill_rate must be positive")

        self.capacity = capacity
        self.refill_rate = refill_rate
        self._time_fn = time_fn
        # Tokens are tracked as a float, not an int, specifically so
        # many small refills (e.g. one call per millisecond) don't
        # lose fractional tokens to truncation - only accumulate to
        # a whole token when the consumer actually asks to spend one.
        self._tokens = float(capacity)
        self._last_refill = time_fn()

    def _refill(self) -> None:
        now = self._time_fn()
        elapsed = now - self._last_refill
        if elapsed <= 0:
            return
        self._tokens = min(self.capacity, self._tokens + elapsed * self.refill_rate)
        self._last_refill = now

    def available_tokens(self) -> float:
        self._refill()
        return self._tokens

    def try_consume(self, amount: float = 1.0) -> bool:
        if amount <= 0:
            raise ValueError("amount must be positive")

        self._refill()
        if self._tokens < amount:
            return False

        self._tokens -= amount
        return True

    def time_until_available(self, amount: float = 1.0) -> float:
        """Seconds until at least `amount` tokens will be available,
        without actually consuming anything - 0 if already enough
        are available right now."""
        self._refill()
        shortfall = amount - self._tokens
        if shortfall <= 0:
            return 0.0
        return shortfall / self.refill_rate
