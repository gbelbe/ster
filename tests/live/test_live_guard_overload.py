"""What the guard around a live call does about an endpoint that struggles: test it, serialise, tell what it said."""

from __future__ import annotations

import pytest

from ster import live_breaker, live_guard, live_watch
from ster import sparql_endpoint as ep
from ster.live_breaker import EndpointOverloaded
from ster.sparql_endpoint import EndpointSource

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

SOURCE = EndpointSource("https://e.example/sparql")
FIRST, SECOND = "first", "second"  # what the two queries of a test answer
WAIT_S = 60.0
COOLDOWN_S = 60.0
RETRY_AFTER_S = 120.0
AFTER = 2


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch) -> Clock:
    moving = Clock()
    monkeypatch.setattr(live_breaker, "_now", moving)
    live_breaker.reset_breakers()
    yield moving
    live_breaker.reset_breakers()


def _open(clock: Clock) -> live_breaker.OverloadBreaker:
    breaker = live_breaker.breaker_for(SOURCE)
    for _ in range(AFTER):
        breaker.timed_out()
    clock.now += COOLDOWN_S
    return breaker


def _canary(monkeypatch, healthy: bool) -> None:
    monkeypatch.setattr(live_watch, "responsive", lambda _source, _wait=None: healthy)


def test_after_the_cooldown_the_endpoint_is_tested_before_anything_of_the_callers_is_sent(
    clock, monkeypatch
):
    _open(clock)
    _canary(monkeypatch, healthy=False)
    made: list[int] = []

    with pytest.raises(EndpointOverloaded) as refused:
        live_guard.guarded(SOURCE, True, lambda _w: made.append(1), WAIT_S)

    assert made == []
    assert str(refused.value) == live_breaker.STILL_BUSY


def test_a_test_that_fails_closes_the_door_for_a_whole_new_cooldown(clock, monkeypatch):
    _open(clock)
    _canary(monkeypatch, healthy=False)
    with pytest.raises(EndpointOverloaded):
        live_guard.guarded(SOURCE, True, lambda _w: "x", WAIT_S)
    clock.now += COOLDOWN_S - 1

    with pytest.raises(EndpointOverloaded, match="left alone"):
        live_guard.guarded(SOURCE, True, lambda _w: "x", WAIT_S)


def test_a_test_that_is_answered_lets_the_callers_query_through(clock, monkeypatch):
    _open(clock)
    _canary(monkeypatch, healthy=True)

    assert live_guard.guarded(SOURCE, True, lambda _w: "rows", WAIT_S) == "rows"

    live_breaker.breaker_for(
        SOURCE
    ).timed_out()  # one timeout is not two: the door was closed again
    assert live_guard.guarded(SOURCE, True, lambda _w: "more", WAIT_S) == "more"


def test_a_slow_answer_makes_the_endpoint_take_one_query_at_a_time(clock, monkeypatch):
    monkeypatch.setattr(live_breaker, "SLOW_ANSWER_S", 0.0)
    live_guard.guarded(SOURCE, True, lambda _w: "slow rows", WAIT_S)
    nested: list[str] = []

    def beside_another(_wait):
        try:
            live_guard.guarded(SOURCE, True, lambda _w: SECOND, WAIT_S)
        except EndpointOverloaded as refused:
            nested.append(str(refused))
        return FIRST

    assert live_guard.guarded(SOURCE, True, beside_another, WAIT_S) == FIRST

    assert nested == [live_breaker._ONE_AT_A_TIME]


def test_a_fast_answer_leaves_queries_free_to_run_together(clock):
    nested: list[str] = []

    def beside_another(_wait):
        nested.append(live_guard.guarded(SOURCE, True, lambda _w: SECOND, WAIT_S))
        return FIRST

    assert live_guard.guarded(SOURCE, True, beside_another, WAIT_S) == FIRST

    assert nested == [SECOND]


def test_a_query_called_too_heavy_does_not_count_against_the_endpoint(clock, monkeypatch):
    def too_heavy(_wait):
        raise live_watch.QueryTooHeavy("too heavy")

    monkeypatch.setattr(live_watch, "run", lambda _source, call: call(WAIT_S))
    for _ in range(AFTER + 1):
        with pytest.raises(live_watch.QueryTooHeavy):
            live_guard.guarded(SOURCE, True, too_heavy, WAIT_S)

    assert live_guard.guarded(SOURCE, True, lambda _w: "rows", WAIT_S) == "rows"


def test_a_saturated_endpoint_counts_like_a_timeout(clock, monkeypatch):
    def saturated(_wait):
        raise live_watch.EndpointBusy("saturated")

    monkeypatch.setattr(live_watch, "run", lambda _source, call: call(WAIT_S))
    for _ in range(AFTER):
        with pytest.raises(live_watch.EndpointBusy):
            live_guard.guarded(SOURCE, True, saturated, WAIT_S)

    with pytest.raises(EndpointOverloaded):
        live_guard.guarded(SOURCE, True, lambda _w: "x", WAIT_S)


def test_a_call_that_does_not_count_is_not_watched(clock, monkeypatch):
    def watched(*_args):
        raise AssertionError("a short question is not checked on")

    monkeypatch.setattr(live_watch, "run", watched)
    waits: list[float] = []

    live_guard.guarded(SOURCE, False, lambda wait: waits.append(wait) or "rows", 7.0)

    assert waits == [7.0]


def test_an_endpoint_that_says_it_is_limiting_us_is_left_alone_as_long_as_it_asks(
    clock, monkeypatch
):
    def limited(_wait):
        raise ep.EndpointRateLimited("429", RETRY_AFTER_S)

    monkeypatch.setattr(live_watch, "run", lambda _source, call: call(WAIT_S))
    with pytest.raises(ep.EndpointRateLimited):
        live_guard.guarded(SOURCE, True, limited, WAIT_S)
    clock.now += COOLDOWN_S + 1  # past the usual cool-down, not past what the endpoint asked

    with pytest.raises(EndpointOverloaded) as refused:
        live_guard.guarded(SOURCE, True, lambda _w: "x", WAIT_S)

    assert "limiting how often this client may ask (HTTP 429)" in str(refused.value)
    assert "for 59 s more" in str(refused.value)


def test_the_breaker_only_waits_what_the_endpoint_asked_when_that_is_longer(clock):
    breaker = live_breaker.breaker_for(SOURCE)
    breaker.rate_limited(1.0)
    clock.now += COOLDOWN_S - 1

    with pytest.raises(EndpointOverloaded):
        breaker.admit()  # the usual cool-down still holds: it is the longer of the two


def test_an_endpoint_that_gave_no_wait_is_left_alone_for_the_usual_cooldown(clock):
    breaker = live_breaker.breaker_for(SOURCE)
    breaker.rate_limited(None)
    clock.now += COOLDOWN_S

    assert breaker.admit() is True  # then it is tested, like any other
