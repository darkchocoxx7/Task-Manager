"""Bounded, process-local rate-limiting primitives for auth integration."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from threading import RLock
import math
import time
from typing import Callable, Sequence


@dataclass(frozen=True, slots=True)
class RateLimitPolicy:
    name: str
    max_attempts: int
    window_seconds: float

    def __post_init__(self) -> None:
        if not self.name or len(self.name) > 64:
            raise ValueError("Rate-limit policy names must contain 1-64 characters.")
        if self.max_attempts < 1 or self.window_seconds <= 0:
            raise ValueError("Rate-limit policy limits must be positive.")


@dataclass(frozen=True, slots=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int | None = None
    reason: str = "allowed"


@dataclass(slots=True)
class _Bucket:
    policy: RateLimitPolicy
    failures: deque[float]


class RateLimiter:
    """Thread-safe fixed-window failure limiter with bounded memory.

    The caller supplies stable, non-secret keys. The limiter intentionally does
    not inspect proxy headers or infer client identity from HTTP requests.
    """

    def __init__(self, max_entries: int = 10_000, time_source: Callable[[], float] | None = None) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be positive.")
        self.max_entries = max_entries
        self._time = time_source or time.monotonic
        self._buckets: dict[tuple[str, str], _Bucket] = {}
        self._lock = RLock()

    @staticmethod
    def _validate_key(key: object) -> str:
        if not isinstance(key, str) or not key or len(key) > 256:
            raise ValueError("Rate-limit keys must contain 1-256 characters.")
        return key

    def _prune_locked(self, now: float) -> None:
        expired = [
            bucket_key
            for bucket_key, bucket in self._buckets.items()
            if not bucket.failures or bucket.failures[-1] + bucket.policy.window_seconds <= now
        ]
        for bucket_key in expired:
            self._buckets.pop(bucket_key, None)

    @staticmethod
    def _retry_after(bucket: _Bucket, now: float) -> int:
        remaining = max(0.0, bucket.failures[0] + bucket.policy.window_seconds - now)
        return max(1, math.ceil(remaining))

    def check(self, policy: RateLimitPolicy, key: object) -> RateLimitDecision:
        normalized_key = self._validate_key(key)
        bucket_key = (policy.name, normalized_key)
        with self._lock:
            now = self._time()
            self._prune_locked(now)
            bucket = self._buckets.get(bucket_key)
            if bucket is None:
                if len(self._buckets) >= self.max_entries:
                    return RateLimitDecision(False, None, "capacity")
                return RateLimitDecision(True)
            if len(bucket.failures) >= policy.max_attempts:
                return RateLimitDecision(False, self._retry_after(bucket, now), "threshold")
            return RateLimitDecision(True)

    def admit_many(
        self,
        requests: Sequence[tuple[RateLimitPolicy, object]],
    ) -> RateLimitDecision:
        """Atomically reserve one attempt in every requested bucket.

        This is used before expensive authentication work. If any bucket is
        full, no bucket is changed, so concurrent requests cannot partially
        consume or bypass a combined client/account policy.
        """

        normalized = [(policy, self._validate_key(key)) for policy, key in requests]
        if not normalized:
            raise ValueError("At least one rate-limit request is required.")
        unique_requests = list(dict.fromkeys((policy.name, key) for policy, key in normalized))
        with self._lock:
            now = self._time()
            self._prune_locked(now)
            buckets: list[tuple[RateLimitPolicy, str, _Bucket | None]] = []
            missing = 0
            for policy_name, key in unique_requests:
                policy = next(policy for policy, item_key in normalized if policy.name == policy_name and item_key == key)
                bucket = self._buckets.get((policy_name, key))
                buckets.append((policy, key, bucket))
                if bucket is None:
                    missing += 1
                elif len(bucket.failures) >= policy.max_attempts:
                    return RateLimitDecision(False, self._retry_after(bucket, now), "threshold")
            if len(self._buckets) + missing > self.max_entries:
                return RateLimitDecision(False, None, "capacity")

            for policy, key, bucket in buckets:
                if bucket is None:
                    bucket = _Bucket(policy=policy, failures=deque())
                    self._buckets[(policy.name, key)] = bucket
                bucket.failures.append(now)
            return RateLimitDecision(True)

    def record_failure(self, policy: RateLimitPolicy, key: object) -> bool:
        normalized_key = self._validate_key(key)
        bucket_key = (policy.name, normalized_key)
        with self._lock:
            now = self._time()
            self._prune_locked(now)
            bucket = self._buckets.get(bucket_key)
            if bucket is None:
                if len(self._buckets) >= self.max_entries:
                    return False
                bucket = _Bucket(policy=policy, failures=deque())
                self._buckets[bucket_key] = bucket
            if len(bucket.failures) >= policy.max_attempts:
                return False
            bucket.failures.append(now)
            return True

    def clear(self, policy: RateLimitPolicy, key: object) -> None:
        normalized_key = self._validate_key(key)
        with self._lock:
            self._buckets.pop((policy.name, normalized_key), None)

    @property
    def entry_count(self) -> int:
        with self._lock:
            self._prune_locked(self._time())
            return len(self._buckets)
