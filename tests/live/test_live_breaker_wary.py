"""An endpoint that struggles without being down is asked one thing at a time, and tested before it is trusted."""

from __future__ import annotations

import pytest

from ster import live_breaker
from ster.live_breaker import EndpointOverloaded, OverloadBreaker

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

AFTER = 2
COOLDOWN_S = 60.0


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


def _breaker(clock: Clock, after: int = AFTER) -> OverloadBreaker:
    return OverloadBreaker(after, COOLDOWN_S, clock)


def test_two_queries_run_together_while_nothing_has_gone_wrong(clock):
    breaker = _breaker(clock)

    assert breaker.admit() is False
    assert breaker.admit() is False


def test_after_a_timeout_a_second_query_is_refused_at_once_while_one_runs(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    breaker.admit()

    with pytest.raises(EndpointOverloaded) as refused:
        breaker.admit()

    assert str(refused.value) == live_breaker._ONE_AT_A_TIME


def test_a_query_that_ended_frees_the_place(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    breaker.admit()
    breaker.release()

    assert breaker.admit() is False


def test_ending_more_queries_than_were_started_does_not_open_extra_places(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    for _ in range(3):
        breaker.release()
    breaker.admit()

    with pytest.raises(EndpointOverloaded):
        breaker.admit()


def test_the_caution_lasts_a_while_and_then_ends(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    breaker.admit()
    clock.now += live_breaker.WARY_FOR_S - 1
    with pytest.raises(EndpointOverloaded):
        breaker.admit()

    clock.now += 1

    assert breaker.admit() is False


def test_a_slow_answer_makes_it_cautious_without_counting_as_a_timeout(clock):
    breaker = _breaker(clock)
    breaker.slow()
    breaker.admit()
    with pytest.raises(EndpointOverloaded):
        breaker.admit()
    breaker.release()
    breaker.release()

    breaker.timed_out()  # one timeout, not two: the slow answer did not count

    assert breaker.admit() is False


def test_a_breaker_switched_off_never_asks_for_one_at_a_time(clock):
    breaker = _breaker(clock, after=0)
    breaker.timed_out()
    breaker.slow()

    assert breaker.admit() is False
    assert breaker.admit() is False


def test_after_the_cooldown_only_one_caller_tests_the_endpoint(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    breaker.timed_out()
    clock.now += COOLDOWN_S

    assert breaker.admit() is True
    with pytest.raises(EndpointOverloaded, match="until its test query is answered"):
        breaker.admit()


def test_a_test_that_is_answered_closes_the_breaker_but_keeps_it_cautious(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    breaker.timed_out()
    clock.now += COOLDOWN_S
    breaker.admit()

    breaker.recovered()

    with pytest.raises(EndpointOverloaded, match="one query runs at a time"):
        breaker.admit()  # still one at a time: the tester has not ended
    breaker.release()
    assert breaker.admit() is False


def test_the_refusal_of_an_open_breaker_still_names_the_timeouts(clock):
    breaker = _breaker(clock)
    breaker.timed_out()
    breaker.timed_out()

    with pytest.raises(EndpointOverloaded) as refused:
        breaker.admit()

    assert "timed out on its last 2 queries" in str(refused.value)
    assert "for 60 s more" in str(refused.value)


def test_an_answer_ends_the_waiting_the_endpoint_asked_for(clock):
    breaker = _breaker(clock)
    breaker.rate_limited(300.0)
    breaker.answered()

    assert breaker.admit() is False
