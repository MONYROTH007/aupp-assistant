"""Retry calls that the AI provider refused because it was busy: a free-tier
rate limit (HTTP 429) or a short overload on its side (HTTP 503)."""

import logging
import time
from collections.abc import Callable
from typing import TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

MAX_ATTEMPTS = 3


class RateLimitError(Exception):
    """The AI provider kept refusing requests: rate limit or overload. Users see "busy"."""


class DailyQuotaError(RateLimitError):
    """The free tier's quota for the whole day is used up. Retrying will not help
    until it resets (Gemini: midnight Pacific time)."""


# 429: rate limit. 503: the provider is overloaded for a moment (Gemini says
# "This model is currently experiencing high demand"); found by the evaluation.
_BUSY_STATUSES = (429, 503)
_BUSY_WORDS = ("429", "RESOURCE_EXHAUSTED", "503 UNAVAILABLE")


def is_rate_limit_error(exc: BaseException) -> bool:
    """Gemini and OpenAI raise different exception types, so check the error itself
    and the error it was raised from for a 429 or 503 status."""
    for error in (exc, exc.__cause__):
        if error is None:
            continue
        status = getattr(error, "status_code", None) or getattr(error, "code", None)
        if status in _BUSY_STATUSES or any(word in str(error) for word in _BUSY_WORDS):
            return True
    return False


def is_daily_quota_error(exc: BaseException) -> bool:
    """Gemini names the exhausted quota; daily ones contain "PerDay"."""
    return any("PerDay" in str(error) for error in (exc, exc.__cause__) if error is not None)


def call_with_retry(func: Callable[[], T], base_delay_seconds: float) -> T:
    """Call func; if the provider is busy, wait base_delay, then 2 x base_delay,
    then give up (3 tries in total)."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return func()
        except Exception as exc:
            if not is_rate_limit_error(exc):
                raise
            if is_daily_quota_error(exc):
                raise DailyQuotaError("The AI provider's daily free-tier quota is used up") from exc
            if attempt == MAX_ATTEMPTS:
                raise RateLimitError("The AI provider's rate limit was reached") from exc
            delay = base_delay_seconds * 2 ** (attempt - 1)
            logger.warning(
                "Provider busy (attempt %d/%d), retrying in %.0f s. Provider said: %s",
                attempt, MAX_ATTEMPTS, delay, str(exc)[:300],
            )
            time.sleep(delay)
    raise AssertionError("unreachable")
