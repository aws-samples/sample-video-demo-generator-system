"""Tests for circuit breaker."""

from src.circuit_breaker import CircuitBreaker, CircuitState


def test_initial_state_closed():
    cb = CircuitBreaker(failure_threshold=3, recovery_timeout=30)
    assert cb.state == CircuitState.CLOSED


def test_opens_after_threshold():
    cb = CircuitBreaker(failure_threshold=3, recovery_timeout=30)
    for _ in range(3):
        cb.record_failure()
    assert cb.state == CircuitState.OPEN


def test_allows_call_when_closed():
    cb = CircuitBreaker(failure_threshold=3, recovery_timeout=30)
    assert cb.can_execute() is True


def test_blocks_call_when_open():
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=30)
    cb.record_failure()
    assert cb.can_execute() is False


def test_success_resets_count():
    cb = CircuitBreaker(failure_threshold=3, recovery_timeout=30)
    cb.record_failure()
    cb.record_failure()
    cb.record_success()
    assert cb.state == CircuitState.CLOSED
