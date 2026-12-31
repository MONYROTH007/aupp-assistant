"""Busy errors from the AI provider are retried, then reported as "busy"."""

import pytest

from app.services import retry


class ProviderError(Exception):
    def __init__(self, status_code: int, text: str) -> None:
        super().__init__(text)
        self.status_code = status_code


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch) -> None:
    monkeypatch.setattr(retry.time, "sleep", lambda seconds: None)


def failing_then(result: str, failures: list[Exception]):
    calls = []

    def func() -> str:
        calls.append(1)
        if len(calls) <= len(failures):
            raise failures[len(calls) - 1]
        return result

    return func, calls


@pytest.mark.parametrize(
    "error",
    [
        ProviderError(429, "RESOURCE_EXHAUSTED"),
        ProviderError(503, "503 UNAVAILABLE. This model is currently experiencing high demand."),
    ],
)
def test_busy_errors_are_retried(error) -> None:
    func, calls = failing_then("answer", [error])
    assert retry.call_with_retry(func, base_delay_seconds=1) == "answer"
    assert len(calls) == 2


def test_gives_up_after_three_tries() -> None:
    func, calls = failing_then("never", [ProviderError(503, "503 UNAVAILABLE")] * 3)
    with pytest.raises(retry.RateLimitError):
        retry.call_with_retry(func, base_delay_seconds=1)
    assert len(calls) == 3


def test_daily_quota_is_not_retried() -> None:
    func, calls = failing_then("never", [ProviderError(429, "Quota exceeded: GenerateRequestsPerDay")])
    with pytest.raises(retry.DailyQuotaError):
        retry.call_with_retry(func, base_delay_seconds=1)
    assert len(calls) == 1


def test_other_errors_are_not_retried() -> None:
    func, calls = failing_then("never", [ValueError("bad request")])
    with pytest.raises(ValueError):
        retry.call_with_retry(func, base_delay_seconds=1)
    assert len(calls) == 1
